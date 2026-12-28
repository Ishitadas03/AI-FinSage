from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import uuid

from fastapi.testclient import TestClient
import pytest

from app.main import app
from app.models.journal import JournalEntry, JournalLine
from app.services.journal_service import JournalService

client = TestClient(app)


def _auth_user():
    uid = uuid.uuid4().hex[:8]
    email = f"b1_{uid}@example.com"
    pwd = "SecurePassword123!"
    assert client.post(
        "/api/v1/auth/register",
        json={"full_name": f"B1 {uid}", "email": email, "password": pwd},
    ).status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    assert login.status_code == 200
    return {"user": login.json()["user"], "headers": {"Authorization": f"Bearer {login.json()['access_token']}"}}


def _create_account(headers, name, account_type="savings", balance="1000.00"):
    r = client.post(
        "/api/v1/accounts",
        json={"name": name, "account_type": account_type, "balance": balance, "currency": "INR"},
        headers=headers,
    )
    assert r.status_code == 201
    return r.json()


def test_income_expense_transfer_create_balanced_journal_entries():
    auth = _auth_user()
    h = auth["headers"]
    sav = _create_account(h, "Savings", "savings", "5000.00")
    chk = _create_account(h, "Checking", "current", "1000.00")

    # Income
    assert client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "amount": "2500.00",
            "transaction_type": "income",
            "category": "salary",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=h,
    ).status_code == 201

    # Expense
    assert client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "amount": "500.00",
            "transaction_type": "expense",
            "category": "food",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=h,
    ).status_code == 201

    # Transfer
    assert client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "destination_account_id": chk["id"],
            "amount": "1000.00",
            "transaction_type": "transfer",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=h,
    ).status_code == 201

    tb = client.get("/api/v1/ledger/trial-balance", headers=h)
    assert tb.status_code == 200
    data = tb.json()
    assert data["is_balanced"] is True
    assert Decimal(data["net_balance"]) == Decimal("0.00")
    assert Decimal(data["total_debits"]) == Decimal("4000.00")
    assert Decimal(data["total_credits"]) == Decimal("4000.00")
    assert data["entry_count"] == 3


def test_unbalanced_journal_posting_rejected(db):
    auth = _auth_user()
    sav = _create_account(auth["headers"], "Savings", "savings", "1000.00")

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        JournalService.post_entry(
            db,
            user_id=uuid.UUID(auth["user"]["id"]),
            entry_date=datetime.now(timezone.utc),
            description="Unbalanced test",
            lines_spec=[
                {"account_id": uuid.UUID(sav["id"]), "direction": "debit", "amount": Decimal("100.00")},
                {"contra_account_type": "income", "direction": "credit", "amount": Decimal("90.00")},
            ],
        )
    assert exc_info.value.status_code == 400
    db.rollback()


def test_posted_journal_entry_and_line_are_immutable(db):
    auth = _auth_user()
    sav = _create_account(auth["headers"], "Savings", "savings", "1000.00")
    tx_res = client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "amount": "300.00",
            "transaction_type": "expense",
            "category": "food",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=auth["headers"],
    )
    assert tx_res.status_code == 201
    tx_id = uuid.UUID(tx_res.json()["id"])

    entry = db.query(JournalEntry).filter(JournalEntry.transaction_id == tx_id).first()
    assert entry is not None
    entry.description = "Tampered"
    with pytest.raises(ValueError, match="immutable"):
        db.flush()
    db.rollback()

    line = db.query(JournalLine).filter(JournalLine.entry_id == entry.id).first()
    assert line is not None
    line.amount = Decimal("999.00")
    with pytest.raises(ValueError, match="immutable"):
        db.flush()
    db.rollback()


def test_transaction_delete_and_update_create_reversals():
    auth = _auth_user()
    h = auth["headers"]
    sav = _create_account(h, "Savings", "savings", "2000.00")

    tx_res = client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "amount": "200.00",
            "transaction_type": "expense",
            "category": "food",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=h,
    )
    tx_id = tx_res.json()["id"]

    # Update amount -> reverses original + posts replacement
    patch_res = client.patch(
        f"/api/v1/transactions/{tx_id}",
        json={"amount": "350.00"},
        headers=h,
    )
    assert patch_res.status_code == 200

    # Delete -> reverses replacement, keeps immutable ledger history
    del_res = client.delete(f"/api/v1/transactions/{tx_id}", headers=h)
    assert del_res.status_code == 200

    entries = client.get("/api/v1/ledger/entries", headers=h).json()
    assert len(entries) == 4  # orig + reversal_for_update + replacement + reversal_for_delete
    assert sum(1 for e in entries if e["status"] == "reversed") == 2
    assert sum(1 for e in entries if e["reverses_entry_id"] is not None) == 2

    tb = client.get("/api/v1/ledger/trial-balance", headers=h).json()
    assert tb["is_balanced"] is True


def test_manual_journal_reversal_prevents_double_reversal():
    auth = _auth_user()
    h = auth["headers"]
    sav = _create_account(h, "Savings", "savings", "1000.00")

    client.post(
        "/api/v1/transactions",
        json={
            "account_id": sav["id"],
            "amount": "150.00",
            "transaction_type": "expense",
            "category": "food",
            "transaction_date": datetime.now(timezone.utc).isoformat(),
        },
        headers=h,
    )
    entries = client.get("/api/v1/ledger/entries", headers=h).json()
    entry_id = entries[0]["id"]

    rev1 = client.post(f"/api/v1/ledger/entries/{entry_id}/reverse", headers=h)
    assert rev1.status_code == 201
    assert rev1.json()["reverses_entry_id"] == entry_id

    rev2 = client.post(f"/api/v1/ledger/entries/{entry_id}/reverse", headers=h)
    assert rev2.status_code == 409


def test_csv_import_posts_balanced_journal_entries():
    auth = _auth_user()
    h = auth["headers"]
    sav = _create_account(h, "CSV Savings", "savings", "1000.00")

    csv_bytes = b"Date,Description,Amount\n2026-01-10,Salary,5000.00\n2026-01-11,Grocery,-250.00\n"
    file_hash = hashlib.sha256(csv_bytes).hexdigest()

    resp = client.post(
        "/api/v1/imports/bank-statement/commit",
        files={"file": ("stmt.csv", csv_bytes, "text/csv")},
        data={
            "account_id": sav["id"],
            "expected_file_hash": file_hash,
            "duplicate_policy": "skip_duplicates",
        },
        headers=h,
    )
    assert resp.status_code == 201
    assert resp.json()["imported_rows"] == 2

    tb = client.get("/api/v1/ledger/trial-balance", headers=h).json()
    assert tb["entry_count"] == 2
    assert tb["is_balanced"] is True
    assert Decimal(tb["total_debits"]) == Decimal("5250.00")
