import base64
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
from pathlib import Path
import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, settings
from app.main import app
from app.models.transaction import Transaction
from app.models.user import User

client = TestClient(app)


def _register_and_login() -> dict:
    uid = uuid.uuid4().hex[:8]
    email = f"phase_a_{uid}@example.com"
    password = "SecurePassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": f"PhaseA {uid}", "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"user": reg.json(), "headers": {"Authorization": f"Bearer {token}"}}


def _sign_svix(svix_id: str, svix_timestamp: str, body_bytes: bytes, secret: str) -> str:
    secret_key = secret[6:] if secret.startswith("whsec_") else secret
    secret_bytes = base64.b64decode(secret_key)
    to_sign = f"{svix_id}.{svix_timestamp}.".encode("utf-8") + body_bytes
    sig = base64.b64encode(hmac.new(secret_bytes, to_sign, hashlib.sha256).digest()).decode("utf-8")
    return f"v1,{sig}"


# ---------------------------------------------------------------------------
# A1: Clerk Webhook Verification & Replay Protection
# ---------------------------------------------------------------------------

def test_clerk_webhook_fails_closed_without_secret_in_production(monkeypatch):
    monkeypatch.setattr(settings, "CLERK_WEBHOOK_SECRET", None)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    resp = client.post(
        "/api/v1/webhooks/clerk",
        json={"type": "user.created", "data": {"id": "user_123"}},
    )
    assert resp.status_code == 503


def test_clerk_webhook_rejects_expired_timestamp(monkeypatch):
    secret = "whsec_" + base64.b64encode(b"super_secret_key_for_svix_test_12").decode("utf-8")
    monkeypatch.setattr(settings, "CLERK_WEBHOOK_SECRET", secret)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    svix_id = f"msg_{uuid.uuid4().hex}"
    old_ts = str(int(time.time()) - 600)  # 10 minutes old (> 300s tolerance)
    body_bytes = json.dumps({"type": "user.created", "data": {"id": "user_old"}}).encode("utf-8")
    sig = _sign_svix(svix_id, old_ts, body_bytes, secret)

    resp = client.post(
        "/api/v1/webhooks/clerk",
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "svix-id": svix_id,
            "svix-timestamp": old_ts,
            "svix-signature": sig,
        },
    )
    assert resp.status_code == 401


def test_clerk_webhook_rejects_invalid_signature(monkeypatch):
    secret = "whsec_" + base64.b64encode(b"super_secret_key_for_svix_test_12").decode("utf-8")
    monkeypatch.setattr(settings, "CLERK_WEBHOOK_SECRET", secret)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    svix_id = f"msg_{uuid.uuid4().hex}"
    ts = str(int(time.time()))
    body_bytes = json.dumps({"type": "user.created", "data": {"id": "user_bad"}}).encode("utf-8")

    resp = client.post(
        "/api/v1/webhooks/clerk",
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "svix-id": svix_id,
            "svix-timestamp": ts,
            "svix-signature": "v1,invalidsignature",
        },
    )
    assert resp.status_code == 401


def test_clerk_webhook_valid_and_idempotent_replay(monkeypatch, db):
    secret = "whsec_" + base64.b64encode(b"super_secret_key_for_svix_test_12").decode("utf-8")
    monkeypatch.setattr(settings, "CLERK_WEBHOOK_SECRET", secret)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    clerk_id = f"clerk_{uuid.uuid4().hex[:10]}"
    email = f"{clerk_id}@example.com"
    svix_id = f"msg_{uuid.uuid4().hex}"
    ts = str(int(time.time()))
    payload = {
        "type": "user.created",
        "data": {
            "id": clerk_id,
            "first_name": "Ada",
            "last_name": "Lovelace",
            "primary_email_address_id": "em_1",
            "email_addresses": [
                {"id": "em_1", "email_address": email, "verification": {"status": "verified"}}
            ],
        },
    }
    body_bytes = json.dumps(payload).encode("utf-8")
    sig = _sign_svix(svix_id, ts, body_bytes, secret)
    headers = {
        "Content-Type": "application/json",
        "svix-id": svix_id,
        "svix-timestamp": ts,
        "svix-signature": sig,
    }

    first = client.post("/api/v1/webhooks/clerk", content=body_bytes, headers=headers)
    assert first.status_code == 200
    assert first.json()["status"] == "success"

    second = client.post("/api/v1/webhooks/clerk", content=body_bytes, headers=headers)
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"

    users = db.query(User).filter(User.clerk_user_id == clerk_id).all()
    assert len(users) == 1


# ---------------------------------------------------------------------------
# A2: Docker Compose & Production Config Validation
# ---------------------------------------------------------------------------

def test_docker_compose_has_no_hardcoded_insecure_jwt_secret():
    compose_path = Path(__file__).resolve().parents[2] / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")
    assert "change_in_production" not in content
    assert "${JWT_SECRET_KEY:?" in content


def test_production_settings_accept_strong_jwt_secret():
    cfg = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        JWT_SECRET_KEY="a_very_strong_random_production_key_with_32_plus_chars_9f8e7d6c",
    )
    assert cfg.ENVIRONMENT == "production"


# ---------------------------------------------------------------------------
# A3: CSV Import Bounds & Concurrent IntegrityError Handling
# ---------------------------------------------------------------------------

def test_csv_commit_rejects_out_of_bounds_max_rows():
    auth = _register_and_login()
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Import Acc", "account_type": "savings", "balance": "100.00", "currency": "INR"},
        headers=auth["headers"],
    ).json()

    csv_bytes = b"Date,Description,Amount\n2026-01-01,Coffee,-50.00\n"
    file_hash = hashlib.sha256(csv_bytes).hexdigest()

    resp = client.post(
        "/api/v1/imports/bank-statement/commit",
        files={"file": ("stmt.csv", csv_bytes, "text/csv")},
        data={
            "account_id": acc["id"],
            "expected_file_hash": file_hash,
            "duplicate_policy": "skip_duplicates",
            "max_rows": "10001",
        },
        headers=auth["headers"],
    )
    assert resp.status_code == 422


def test_csv_commit_returns_409_on_concurrent_integrity_error(monkeypatch, db):
    auth = _register_and_login()
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Concurrent Import Acc", "account_type": "savings", "balance": "100.00", "currency": "INR"},
        headers=auth["headers"],
    ).json()

    csv_bytes = b"Date,Description,Amount\n2026-01-02,Tea,-25.00\n"
    file_hash = hashlib.sha256(csv_bytes).hexdigest()

    from sqlalchemy.orm import Session
    orig_flush = Session.flush

    def raise_integrity_on_tx_flush(self, *args, **kwargs):
        if any(isinstance(obj, Transaction) for obj in self.new):
            raise IntegrityError("INSERT", {}, Exception("UNIQUE constraint failed"))
        return orig_flush(self, *args, **kwargs)

    monkeypatch.setattr(Session, "flush", raise_integrity_on_tx_flush)

    resp = client.post(
        "/api/v1/imports/bank-statement/commit",
        files={"file": ("stmt.csv", csv_bytes, "text/csv")},
        data={
            "account_id": acc["id"],
            "expected_file_hash": file_hash,
            "duplicate_policy": "skip_duplicates",
        },
        headers=auth["headers"],
    )
    assert resp.status_code == 409
    assert "concurrent import" in resp.json()["detail"].lower()


# ---------------------------------------------------------------------------
# A4: Idempotency-Key on Financial Mutation Endpoints
# ---------------------------------------------------------------------------

def test_create_transaction_idempotency_replay_and_conflict():
    auth = _register_and_login()
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Idem Checking", "account_type": "savings", "balance": "1000.00", "currency": "INR"},
        headers=auth["headers"],
    ).json()

    idem_key = f"tx-{uuid.uuid4().hex}"
    payload = {
        "account_id": acc["id"],
        "amount": "200.00",
        "transaction_type": "expense",
        "category": "food",
        "transaction_date": datetime.now(timezone.utc).isoformat(),
    }

    first = client.post(
        "/api/v1/transactions",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert first.status_code == 201

    replay = client.post(
        "/api/v1/transactions",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]

    # Balance should only be debited once (1000 - 200 = 800)
    acc_after = client.get(f"/api/v1/accounts/{acc['id']}", headers=auth["headers"]).json()
    assert Decimal(acc_after["current_balance"]) == Decimal("800.00")

    # Reusing same key with different payload -> 409 Conflict
    conflict_payload = {**payload, "amount": "250.00"}
    conflict = client.post(
        "/api/v1/transactions",
        json=conflict_payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert conflict.status_code == 409


def test_create_transaction_idempotency_rolls_back_on_error():
    auth = _register_and_login()
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Retry Acc", "account_type": "savings", "balance": "500.00", "currency": "INR"},
        headers=auth["headers"],
    ).json()

    idem_key = f"tx-retry-{uuid.uuid4().hex}"
    bad_payload = {
        "account_id": str(uuid.uuid4()),  # nonexistent
        "amount": "50.00",
        "transaction_type": "expense",
        "category": "food",
        "transaction_date": datetime.now(timezone.utc).isoformat(),
    }
    fail_resp = client.post(
        "/api/v1/transactions",
        json=bad_payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert fail_resp.status_code == 400

    # Retrying with valid payload and same key should succeed because failed attempt rolled back
    good_payload = {**bad_payload, "account_id": acc["id"]}
    ok_resp = client.post(
        "/api/v1/transactions",
        json=good_payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert ok_resp.status_code == 201


def test_goal_contribution_idempotency():
    auth = _register_and_login()
    goal = client.post(
        "/api/v1/goals",
        json={
            "name": "Emergency Fund",
            "goal_type": "emergency_fund",
            "target_amount": "1000.00",
            "target_date": "2027-12-31",
            "priority": "high",
        },
        headers=auth["headers"],
    ).json()

    idem_key = f"goal-{uuid.uuid4().hex}"
    payload = {"amount": "400.00", "contribution_date": date.today().isoformat(), "note": "Deposit 1"}

    r1 = client.post(
        f"/api/v1/goals/{goal['id']}/contributions",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    r2 = client.post(
        f"/api/v1/goals/{goal['id']}/contributions",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]

    contributions = client.get(f"/api/v1/goals/{goal['id']}/contributions", headers=auth["headers"]).json()
    assert len(contributions) == 1
    assert Decimal(contributions[0]["amount"]) == Decimal("400.00")


def test_recurring_bill_post_payment_idempotency():
    auth = _register_and_login()
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Bill Acc", "account_type": "savings", "balance": "2000.00", "currency": "INR"},
        headers=auth["headers"],
    ).json()

    bill = client.post(
        "/api/v1/recurring-bills",
        json={
            "name": "Internet",
            "amount": "500.00",
            "frequency": "monthly",
            "start_date": "2026-01-15",
            "account_id": acc["id"],
            "category": "bills",
        },
        headers=auth["headers"],
    ).json()

    idem_key = f"bill-{uuid.uuid4().hex}"
    payload = {"payment_date": "2026-01-15"}

    r1 = client.post(
        f"/api/v1/recurring-bills/{bill['id']}/post-payment",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    r2 = client.post(
        f"/api/v1/recurring-bills/{bill['id']}/post-payment",
        json=payload,
        headers={**auth["headers"], "Idempotency-Key": idem_key},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["transaction"]["id"] == r2.json()["transaction"]["id"]
    assert r1.json()["bill"]["next_due_date"] == r2.json()["bill"]["next_due_date"]

    acc_after = client.get(f"/api/v1/accounts/{acc['id']}", headers=auth["headers"]).json()
    assert Decimal(acc_after["current_balance"]) == Decimal("1500.00")
