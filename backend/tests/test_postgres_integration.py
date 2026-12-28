"""
PostgreSQL Integration, Concurrency, Trigger & Migration Tests.

Requires a real PostgreSQL database via TEST_DATABASE_URL, e.g.:
  TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5434/finsage_test

Skipped automatically when TEST_DATABASE_URL is not configured so local SQLite
unit runs never falsely claim PostgreSQL coverage.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.idempotency import acquire_idempotency, complete_idempotency, compute_request_hash
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.financial_goal import FinancialGoal
from app.models.journal import JournalEntry, JournalLine
from app.models.recurring_bill import RecurringBill
from app.models.user import User
from app.models.webhook_event import WebhookEvent
from app.schemas.goal_contributions import GoalContributionCreate
from app.schemas.recurring_bill import RecurringBillPostPaymentRequest
from app.schemas.transaction import TransactionCreate, TransactionType
from app.schemas.user import UserDeleteRequest
from app.services.account_service import AccountService
from app.services.data_management_service import DataManagementService
from app.services.goal_contribution_service import GoalContributionService
from app.services.journal_service import JournalService
from app.services.recurring_bill_service import RecurringBillService
from app.services.transaction_service import TransactionService

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL or not TEST_DATABASE_URL.startswith("postgresql"),
    reason="Set TEST_DATABASE_URL to a PostgreSQL URL to run PostgreSQL integration tests.",
)


@pytest.fixture(scope="module")
def pg_session_factory():
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)

    engine = create_engine(TEST_DATABASE_URL, pool_size=12, max_overflow=12)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public;"))

    # Verify upgrade -> downgrade -> upgrade cycle (016 -> head -> 016 -> head) on real PostgreSQL 16
    command.upgrade(alembic_cfg, "016_add_user_status_column")
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "016_add_user_status_column")
    command.upgrade(alembic_cfg, "head")

    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield SessionFactory
    engine.dispose()


def test_postgres_deferred_balance_trigger_and_immutability(pg_session_factory):
    db = pg_session_factory()
    try:
        user = User(
            id=uuid.uuid4(),
            full_name="PG Trigger User",
            email=f"pg_trig_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="hash",
        )
        db.add(user)
        db.flush()

        acc = Account(
            id=uuid.uuid4(),
            user_id=user.id,
            name="PG Cash",
            account_type="savings",
            balance=Decimal("1000.00"),
            currency="INR",
        )
        db.add(acc)
        db.commit()

        # 1. Unbalanced entry rejected by DEFERRABLE INITIALLY DEFERRED trigger
        entry = JournalEntry(
            id=uuid.uuid4(),
            user_id=user.id,
            entry_date=datetime.now(timezone.utc),
            description="Unbalanced PG test",
            status="posted",
            currency="INR",
        )
        db.add(entry)
        db.flush()

        db.add(
            JournalLine(
                id=uuid.uuid4(),
                entry_id=entry.id,
                line_no=1,
                account_id=acc.id,
                direction="debit",
                amount=Decimal("100.00"),
                signed_amount=Decimal("100.00"),
            )
        )
        db.add(
            JournalLine(
                id=uuid.uuid4(),
                entry_id=entry.id,
                line_no=2,
                contra_account_type="income",
                direction="credit",
                amount=Decimal("50.00"),
                signed_amount=Decimal("-50.00"),
            )
        )
        with pytest.raises(DBAPIError, match="unbalanced"):
            db.commit()
        db.rollback()

        # 2. Valid transaction creates immutable journal entry & lines blocked by PG triggers
        tx = TransactionService.create_transaction(
            db,
            user.id,
            TransactionCreate(
                account_id=acc.id,
                amount=Decimal("250.00"),
                transaction_type=TransactionType.INCOME,
                transaction_date=datetime.now(timezone.utc),
            ),
        )
        posted_entry = db.query(JournalEntry).filter(JournalEntry.transaction_id == tx.id).first()
        assert posted_entry is not None

        with pytest.raises(DBAPIError, match="immutable"):
            db.execute(
                text("UPDATE journal_entries SET description = 'tamper' WHERE id = :id"),
                {"id": posted_entry.id},
            )
        db.rollback()

        with pytest.raises(DBAPIError, match="immutable"):
            db.execute(
                text("DELETE FROM journal_lines WHERE entry_id = :id"),
                {"id": posted_entry.id},
            )
        db.rollback()

        # 3. Duplicate active journal entry for same transaction_id rejected by partial unique index
        dup_entry = JournalEntry(
            id=uuid.uuid4(),
            user_id=user.id,
            transaction_id=tx.id,
            entry_date=datetime.now(timezone.utc),
            description="Duplicate active entry",
            status="posted",
            currency="INR",
        )
        db.add(dup_entry)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_postgres_account_reconciliation_asset_and_credit_card(pg_session_factory):
    db = pg_session_factory()
    try:
        user = User(
            id=uuid.uuid4(),
            full_name="Recon User",
            email=f"pg_recon_{uuid.uuid4().hex[:8]}@example.com",
            password_hash="h",
        )
        db.add(user)
        db.flush()

        sav = Account(
            id=uuid.uuid4(),
            user_id=user.id,
            name="Savings",
            account_type="savings",
            balance=Decimal("5000.00"),
            currency="INR",
        )
        card = Account(
            id=uuid.uuid4(),
            user_id=user.id,
            name="Visa",
            account_type="credit_card",
            balance=Decimal("1000.00"),
            credit_limit=Decimal("50000.00"),
            currency="INR",
        )
        db.add_all([sav, card])
        db.commit()

        # Income to savings (+1200.55)
        TransactionService.create_transaction(
            db,
            user.id,
            TransactionCreate(
                account_id=sav.id,
                amount=Decimal("1200.55"),
                transaction_type=TransactionType.INCOME,
                transaction_date=datetime.now(timezone.utc),
            ),
        )
        # Expense on credit card (+450.25 debt)
        TransactionService.create_transaction(
            db,
            user.id,
            TransactionCreate(
                account_id=card.id,
                amount=Decimal("450.25"),
                transaction_type=TransactionType.EXPENSE,
                transaction_date=datetime.now(timezone.utc),
            ),
        )
        # Transfer from savings to pay credit card (-300.00 sav, -300.00 card debt)
        TransactionService.create_transaction(
            db,
            user.id,
            TransactionCreate(
                account_id=sav.id,
                destination_account_id=card.id,
                amount=Decimal("300.00"),
                transaction_type=TransactionType.TRANSFER,
                transaction_date=datetime.now(timezone.utc),
            ),
        )

        assert AccountService.calculate_account_balance(db, sav) == Decimal("5900.55")
        assert JournalService.reconcile_account_balance(db, account=sav) == Decimal("5900.55")
        assert AccountService.calculate_account_balance(db, card) == Decimal("1150.25")
        assert JournalService.reconcile_account_balance(db, account=card) == Decimal("1150.25")

        tb = JournalService.get_trial_balance(db, user_id=user.id)
        assert tb["is_balanced"] is True
        assert tb["net_balance"] == Decimal("0.00")
    finally:
        db.close()


def test_postgres_concurrent_transfers_no_deadlocks(pg_session_factory):
    db = pg_session_factory()
    user_id = uuid.uuid4()
    a_id = uuid.uuid4()
    b_id = uuid.uuid4()
    try:
        db.add(User(id=user_id, full_name="Conc User", email=f"pg_conc_{user_id.hex[:8]}@example.com", password_hash="h"))
        db.flush()
        db.add(Account(id=a_id, user_id=user_id, name="A", account_type="savings", balance=Decimal("10000.00"), currency="INR"))
        db.add(Account(id=b_id, user_id=user_id, name="B", account_type="current", balance=Decimal("10000.00"), currency="INR"))
        db.commit()
    finally:
        db.close()

    def do_transfer(forward: bool):
        s = pg_session_factory()
        try:
            src, dst = (a_id, b_id) if forward else (b_id, a_id)
            TransactionService.create_transaction(
                s,
                user_id,
                TransactionCreate(
                    account_id=src,
                    destination_account_id=dst,
                    amount=Decimal("100.00"),
                    transaction_type=TransactionType.TRANSFER,
                    transaction_date=datetime.now(timezone.utc),
                ),
            )
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(do_transfer, i % 2 == 0) for i in range(10)]
        for f in futures:
            f.result()

    verify = pg_session_factory()
    try:
        acc_a = verify.get(Account, a_id)
        acc_b = verify.get(Account, b_id)
        bal_a = AccountService.calculate_account_balance(verify, acc_a)
        bal_b = AccountService.calculate_account_balance(verify, acc_b)
        assert bal_a + bal_b == Decimal("20000.00")
        assert JournalService.reconcile_account_balance(verify, account=acc_a) == bal_a
        assert JournalService.reconcile_account_balance(verify, account=acc_b) == bal_b
    finally:
        verify.close()


def test_postgres_concurrent_goal_contributions_enforce_cap(pg_session_factory):
    db = pg_session_factory()
    user_id = uuid.uuid4()
    goal_id = uuid.uuid4()
    try:
        db.add(User(id=user_id, full_name="Goal Conc", email=f"pg_goal_{user_id.hex[:8]}@example.com", password_hash="h"))
        db.flush()
        db.add(
            FinancialGoal(
                id=goal_id,
                user_id=user_id,
                name="Laptop",
                goal_type="purchase",
                target_amount=Decimal("100.00"),
                target_date=date(2027, 12, 31),
                priority="high",
                status="active",
            )
        )
        db.commit()
    finally:
        db.close()

    def contribute():
        s = pg_session_factory()
        try:
            GoalContributionService.create_contribution(
                s,
                user_id,
                goal_id,
                GoalContributionCreate(amount=Decimal("60.00"), contribution_date=date.today()),
            )
            return "ok"
        except Exception:
            s.rollback()
            return "rejected"
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: contribute(), range(4)))

    assert results.count("ok") == 1
    assert results.count("rejected") == 3


def test_postgres_concurrent_recurring_bill_payments_serialized(pg_session_factory):
    db = pg_session_factory()
    user_id = uuid.uuid4()
    acc_id = uuid.uuid4()
    bill_id = uuid.uuid4()
    try:
        db.add(User(id=user_id, full_name="Bill Conc", email=f"pg_bill_{user_id.hex[:8]}@example.com", password_hash="h"))
        db.flush()
        db.add(Account(id=acc_id, user_id=user_id, name="Bill Sav", account_type="savings", balance=Decimal("5000.00"), currency="INR"))
        db.flush()
        db.add(
            RecurringBill(
                id=bill_id,
                user_id=user_id,
                account_id=acc_id,
                name="Rent",
                category="rent",
                amount=Decimal("1000.00"),
                frequency="monthly",
                start_date=date(2026, 1, 1),
                next_due_date=date(2026, 1, 1),
                status="active",
            )
        )
        db.commit()
    finally:
        db.close()

    def post_once():
        s = pg_session_factory()
        try:
            tx, bill = RecurringBillService.post_bill_payment(
                s,
                user_id,
                bill_id,
                RecurringBillPostPaymentRequest(payment_date=date(2026, 1, 1)),
            )
            return str(tx.id)
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        tx_ids = list(pool.map(lambda _: post_once(), range(2)))

    assert len(set(tx_ids)) == 2
    verify = pg_session_factory()
    try:
        bill = verify.get(RecurringBill, bill_id)
        # Serialized FOR UPDATE ensures next_due_date advances cleanly twice: Jan -> Feb -> Mar
        assert bill.next_due_date == date(2026, 3, 1)
    finally:
        verify.close()


def test_postgres_concurrent_idempotency_key_and_mismatch(pg_session_factory):
    db = pg_session_factory()
    user_id = uuid.uuid4()
    acc_id = uuid.uuid4()
    try:
        db.add(User(id=user_id, full_name="Idem PG", email=f"pg_idem_{user_id.hex[:8]}@example.com", password_hash="h"))
        db.flush()
        db.add(Account(id=acc_id, user_id=user_id, name="Idem Sav", account_type="savings", balance=Decimal("1000.00"), currency="INR"))
        db.commit()
    finally:
        db.close()

    idem_key = f"pg-idem-{uuid.uuid4().hex}"
    payload = TransactionCreate(
        account_id=acc_id,
        amount=Decimal("150.00"),
        transaction_type=TransactionType.EXPENSE,
        transaction_date=datetime.now(timezone.utc),
    )
    req_hash = compute_request_hash(payload)

    def run_idempotent():
        s = pg_session_factory()
        try:
            state = acquire_idempotency(s, user_id=user_id, scope="POST:/tx", key=idem_key, request_hash=req_hash)
            if state.is_replay:
                return state.replay_body["tx_id"]
            tx = TransactionService.create_transaction(s, user_id, payload, commit=False)
            complete_idempotency(s, state.record, status_code=201, response_body={"tx_id": str(tx.id)}, commit=True)
            return str(tx.id)
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        returned_ids = list(pool.map(lambda _: run_idempotent(), range(4)))

    # All 4 concurrent threads received the exact same transaction ID
    assert len(set(returned_ids)) == 1

    # Different payload with same key -> 409 Conflict
    s2 = pg_session_factory()
    try:
        diff_hash = compute_request_hash({"amount": "999.00"})
        with pytest.raises(HTTPException) as exc:
            acquire_idempotency(s2, user_id=user_id, scope="POST:/tx", key=idem_key, request_hash=diff_hash)
        assert exc.value.status_code == 409
    finally:
        s2.close()


def test_postgres_webhook_rollback_allows_retry_on_failure(pg_session_factory):
    svix_id = f"svix_{uuid.uuid4().hex}"
    s1 = pg_session_factory()
    try:
        s1.add(WebhookEvent(id=uuid.uuid4(), provider="clerk", event_id=svix_id, event_type="user.created"))
        s1.flush()
        # Simulate failure during user processing -> rollback must undo WebhookEvent
        s1.rollback()
    finally:
        s1.close()

    # Provider retry with the same svix_id succeeds
    s2 = pg_session_factory()
    try:
        s2.add(WebhookEvent(id=uuid.uuid4(), provider="clerk", event_id=svix_id, event_type="user.created"))
        s2.commit()
        count = s2.query(WebhookEvent).filter(WebhookEvent.event_id == svix_id).count()
        assert count == 1
    finally:
        s2.close()


def test_postgres_user_deletion_preserves_immutable_journal_and_audit(pg_session_factory):
    import hashlib

    db = pg_session_factory()
    user_id = uuid.uuid4()
    email = f"pg_del_{user_id.hex[:8]}@example.com"
    try:
        user = User(
            id=user_id,
            full_name="Delete Me",
            email=email,
            password_hash="h",
        )
        db.add(user)
        db.flush()

        acc = Account(
            id=uuid.uuid4(),
            user_id=user_id,
            name="Retained Sav",
            account_type="savings",
            balance=Decimal("1000.00"),
            currency="INR",
        )
        db.add(acc)
        db.commit()

        acc_id = acc.id
        tx = TransactionService.create_transaction(
            db,
            user_id,
            TransactionCreate(
                account_id=acc_id,
                amount=Decimal("250.00"),
                transaction_type=TransactionType.EXPENSE,
                transaction_date=datetime.now(timezone.utc),
            ),
        )
        entry_id = db.query(JournalEntry.id).filter(JournalEntry.transaction_id == tx.id).scalar()
        assert entry_id is not None

        res = DataManagementService.delete_user_account(
            db,
            user,
            UserDeleteRequest(
                confirm_email=email,
                confirmation_text="DELETE MY ACCOUNT",
                reason="PG retention test",
            ),
        )
        assert res.status == "deleted"

        # User & Account PII are deleted
        assert db.get(User, user_id) is None
        assert db.get(Account, acc_id) is None

        # JournalEntry & JournalLines are preserved, anonymized, and balanced
        expected_user_ref = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()
        expected_acc_ref = hashlib.sha256(str(acc_id).encode("utf-8")).hexdigest()

        retained_entry = db.get(JournalEntry, entry_id)
        assert retained_entry is not None
        assert retained_entry.user_id is None
        assert retained_entry.retained_user_ref == expected_user_ref
        assert retained_entry.transaction_id is None

        retained_lines = db.query(JournalLine).filter(JournalLine.entry_id == entry_id).all()
        assert len(retained_lines) == 2
        assert sum(ln.signed_amount for ln in retained_lines) == Decimal("0.00")
        assert any(ln.retained_account_ref == expected_acc_ref and ln.account_id is None for ln in retained_lines)

        # Audit log retention record exists
        del_audit = (
            db.query(AuditLog)
            .filter(AuditLog.action == "ACCOUNT_DELETED")
            .all()
        )
        assert any((a.details or {}).get("retained_user_ref") == expected_user_ref for a in del_audit)
    finally:
        db.close()


def test_postgres_rls_enforces_tenant_isolation(pg_session_factory):
    from app.models.organization import Organization

    db = pg_session_factory()
    try:
        u1 = User(id=uuid.uuid4(), full_name="T1", email=f"rls1_{uuid.uuid4().hex[:6]}@e.com", password_hash="h")
        u2 = User(id=uuid.uuid4(), full_name="T2", email=f"rls2_{uuid.uuid4().hex[:6]}@e.com", password_hash="h")
        org1 = Organization(id=uuid.uuid4(), name="Org 1", slug=f"org1-{uuid.uuid4().hex[:6]}")
        org2 = Organization(id=uuid.uuid4(), name="Org 2", slug=f"org2-{uuid.uuid4().hex[:6]}")
        db.add_all([u1, u2, org1, org2])
        db.flush()

        acc1 = Account(id=uuid.uuid4(), user_id=u1.id, organization_id=org1.id, name="Org1 Acc", account_type="savings", balance=Decimal("100.00"), currency="INR")
        acc2 = Account(id=uuid.uuid4(), user_id=u2.id, organization_id=org2.id, name="Org2 Acc", account_type="savings", balance=Decimal("200.00"), currency="INR")
        db.add_all([acc1, acc2])
        db.commit()

        org1_id, acc1_id, acc2_id = org1.id, acc1.id, acc2.id

        # PostgreSQL SUPERUSER (postgres) bypasses RLS; test with a NOSUPERUSER NOBYPASSRLS app role
        db.execute(text("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'finsage_rls_test') THEN CREATE ROLE finsage_rls_test NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS; END IF; END $$;"))
        db.execute(text("GRANT USAGE ON SCHEMA public TO finsage_rls_test;"))
        db.execute(text("GRANT SELECT ON accounts TO finsage_rls_test;"))
        db.execute(text("SET LOCAL ROLE finsage_rls_test;"))

        # Bind RLS context to org1 -> raw SELECT on accounts must only see acc1
        db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": str(org1_id)})
        visible_ids = [r[0] for r in db.execute(text("SELECT id FROM accounts")).fetchall()]
        assert acc1_id in visible_ids
        assert acc2_id not in visible_ids
        db.rollback()
    finally:
        db.close()
