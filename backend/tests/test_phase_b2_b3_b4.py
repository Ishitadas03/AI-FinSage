from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request

from app.core.config import settings
from app.core.rate_limiter import DistributedRateLimiter
from app.main import app
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.user import User
from app.services.account_service import AccountService
from app.services.audit_log_service import AuditLogService
from app.services.transaction_service import TransactionService

client = TestClient(app)


def _auth_user():
    uid = uuid.uuid4().hex[:8]
    email = f"b234_{uid}@example.com"
    pwd = "SecurePassword123!"
    assert client.post(
        "/api/v1/auth/register",
        json={"full_name": f"B234 {uid}", "email": email, "password": pwd},
    ).status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    assert login.status_code == 200
    return {"user": login.json()["user"], "headers": {"Authorization": f"Bearer {login.json()['access_token']}"}}


def _fake_request(ip: str = "127.0.0.1") -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/test",
        "headers": [],
        "client": (ip, 12345),
    }
    return Request(scope)


# ---------------------------------------------------------------------------
# B2: Database Integrity CHECK Constraints
# ---------------------------------------------------------------------------

def test_db_check_constraints_reject_invalid_financial_data(db, test_user):
    acc = Account(
        id=uuid.uuid4(),
        user_id=test_user.id,
        name="Valid Savings",
        account_type="savings",
        balance=Decimal("100.00"),
        currency="INR",
    )
    db.add(acc)
    db.commit()

    # 1. Negative transaction amount
    bad_tx = Transaction(
        id=uuid.uuid4(),
        user_id=test_user.id,
        account_id=acc.id,
        amount=Decimal("-10.00"),
        transaction_type="expense",
        transaction_date=datetime.now(timezone.utc),
    )
    db.add(bad_tx)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # 2. Invalid transaction_type
    bad_type_tx = Transaction(
        id=uuid.uuid4(),
        user_id=test_user.id,
        account_id=acc.id,
        amount=Decimal("10.00"),
        transaction_type="crypto_airdrop",
        transaction_date=datetime.now(timezone.utc),
    )
    db.add(bad_type_tx)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # 3. Transfer without destination_account_id
    bad_transfer = Transaction(
        id=uuid.uuid4(),
        user_id=test_user.id,
        account_id=acc.id,
        destination_account_id=None,
        amount=Decimal("50.00"),
        transaction_type="transfer",
        transaction_date=datetime.now(timezone.utc),
    )
    db.add(bad_transfer)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # 4. Credit limit on non-credit-card account
    bad_acc = Account(
        id=uuid.uuid4(),
        user_id=test_user.id,
        name="Bad Savings",
        account_type="savings",
        balance=Decimal("0.00"),
        credit_limit=Decimal("5000.00"),
        currency="INR",
    )
    db.add(bad_acc)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # 5. Invalid user status
    bad_user = User(
        id=uuid.uuid4(),
        full_name="Bad Status",
        email=f"bad_{uuid.uuid4().hex[:6]}@example.com",
        status="hacked",
    )
    db.add(bad_user)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


# ---------------------------------------------------------------------------
# B3: Query Performance & AuditLog Count Fix
# ---------------------------------------------------------------------------

def test_list_user_accounts_avoids_n_plus_one_queries(db):
    auth = _auth_user()
    h = auth["headers"]
    user_id = uuid.UUID(auth["user"]["id"])

    # Upgrade workspace to 'pro' so creating 8 accounts is allowed (free plan max_accounts=5)
    from app.models.organization import Membership
    from app.models.subscription import Subscription

    m = db.query(Membership).filter(Membership.user_id == user_id).first()
    if m:
        sub = db.query(Subscription).filter(Subscription.organization_id == m.organization_id).first()
        if sub:
            sub.plan = "pro"
            db.commit()

    # Create 8 accounts with transactions
    for i in range(8):
        acc = client.post(
            "/api/v1/accounts",
            json={"name": f"Acc {i}", "account_type": "savings", "balance": "100.00", "currency": "INR"},
            headers=h,
        ).json()
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"],
                "amount": "25.00",
                "transaction_type": "income",
                "category": "salary",
                "transaction_date": datetime.now(timezone.utc).isoformat(),
            },
            headers=h,
        )

    query_count = 0

    def count_queries(conn, cursor, statement, parameters, context, executemany):
        nonlocal query_count
        query_count += 1

    event.listen(db.bind, "before_cursor_execute", count_queries)
    try:
        accounts = AccountService.list_user_accounts(db, user_id)
    finally:
        event.remove(db.bind, "before_cursor_execute", count_queries)

    assert len(accounts) == 8
    assert all(a.current_balance == Decimal("125.00") for a in accounts)
    # 1 query for accounts + 1 for source_totals + 1 for transfers_in = 3 queries (not 17!)
    assert query_count <= 4


def test_calculate_user_cashflow_sql_aggregation(db):
    auth = _auth_user()
    h = auth["headers"]
    user_id = uuid.UUID(auth["user"]["id"])
    a1 = client.post(
        "/api/v1/accounts",
        json={"name": "A1", "account_type": "savings", "balance": "1000.00", "currency": "INR"},
        headers=h,
    ).json()
    a2 = client.post(
        "/api/v1/accounts",
        json={"name": "A2", "account_type": "current", "balance": "0.00", "currency": "INR"},
        headers=h,
    ).json()

    client.post(
        "/api/v1/transactions",
        json={"account_id": a1["id"], "amount": "1500.00", "transaction_type": "income", "category": "salary", "transaction_date": datetime.now(timezone.utc).isoformat()},
        headers=h,
    )
    client.post(
        "/api/v1/transactions",
        json={"account_id": a1["id"], "amount": "400.00", "transaction_type": "expense", "category": "food", "transaction_date": datetime.now(timezone.utc).isoformat()},
        headers=h,
    )
    client.post(
        "/api/v1/transactions",
        json={"account_id": a1["id"], "destination_account_id": a2["id"], "amount": "300.00", "transaction_type": "transfer", "transaction_date": datetime.now(timezone.utc).isoformat()},
        headers=h,
    )

    cf = TransactionService.calculate_user_cashflow(db, user_id)
    assert cf["total_income"] == Decimal("1500.00")
    assert cf["total_expense"] == Decimal("400.00")
    assert cf["net_savings"] == Decimal("1100.00")


def test_audit_log_list_filtered_total_matches_category(db, test_user):
    AuditLogService.log_action(db, test_user.id, "LOGIN", category="security")
    AuditLogService.log_action(db, test_user.id, "LOGIN_2", category="security")
    AuditLogService.log_action(db, test_user.id, "EXPORT", category="data")

    res = AuditLogService.list_user_logs(db, test_user.id, category="data")
    assert len(res.logs) == 1
    assert res.total == 1


# ---------------------------------------------------------------------------
# B4: Redis-Backed Rate Limiting & Failure Scenarios
# ---------------------------------------------------------------------------

def test_redis_rate_limiter_enforces_limit_and_fails_closed_in_prod(monkeypatch):
    import app.core.rate_limiter as rl_mod

    class FakeRedis:
        def __init__(self):
            self.calls = 0

        def eval(self, script, numkeys, key, limit, window):
            self.calls += 1
            if self.calls <= 2:
                return [1, 2 - self.calls, 0]
            return [0, 0, 12]

    fake_redis = FakeRedis()
    monkeypatch.setattr(settings, "REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setattr(rl_mod, "_get_redis_client", lambda: fake_redis)

    limiter = DistributedRateLimiter("test_ns", max_requests=2, window_seconds=60)
    req = _fake_request()

    limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    with pytest.raises(HTTPException) as exc:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "12"

    # Simulate Redis outage in production -> fail closed 503
    class BrokenRedis:
        def eval(self, *args, **kwargs):
            raise ConnectionError("Redis unreachable")

    monkeypatch.setattr(rl_mod, "_get_redis_client", lambda: BrokenRedis())
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEBUG", False)

    with pytest.raises(HTTPException) as prod_exc:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert prod_exc.value.status_code == 503

    # Simulate missing REDIS_URL in production -> fail closed 503 (never silent in-memory fallback)
    monkeypatch.setattr(settings, "REDIS_URL", None)
    monkeypatch.setattr(rl_mod, "_get_redis_client", lambda: None)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "DEBUG", False)
    with pytest.raises(HTTPException) as missing_redis_exc:
        limiter.check_rate_limit(req, subject_id="u1", force_in_tests=True)
    assert missing_redis_exc.value.status_code == 503

    # Simulate Redis outage in development -> graceful in-memory fallback
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "DEBUG", True)
    limiter.check_rate_limit(req, subject_id="u2", force_in_tests=True)
