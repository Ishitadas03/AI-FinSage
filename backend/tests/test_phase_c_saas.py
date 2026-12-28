from datetime import date, timedelta
from decimal import Decimal
import hashlib
import hmac
import json
import time
import uuid

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models.notification import Notification
from app.models.recurring_bill import RecurringBill
from app.services.scheduler_service import SchedulerService

client = TestClient(app)


def _register_user(prefix: str = "c") -> dict:
    uid = uuid.uuid4().hex[:8]
    email = f"{prefix}_{uid}@example.com"
    pwd = "SecurePassword123!"
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": f"User {uid}", "email": email, "password": pwd},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    assert login.status_code == 200
    return {
        "user": login.json()["user"],
        "email": email,
        "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
    }


def _sign_stripe(payload_bytes: bytes, secret: str) -> str:
    ts = int(time.time())
    signed = f"{ts}.".encode("utf-8") + payload_bytes
    sig = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


def test_c1_c2_multi_tenancy_and_rbac_matrix():
    owner = _register_user("owner")
    viewer = _register_user("viewer")

    orgs = client.get("/api/v1/organizations", headers=owner["headers"]).json()
    assert len(orgs) >= 1
    assert orgs[0]["is_personal"] is True
    assert orgs[0]["role"] == "owner"

    team_org = client.post(
        "/api/v1/organizations",
        json={"name": "Acme Finance Team"},
        headers=owner["headers"],
    )
    assert team_org.status_code == 201
    org_id = team_org.json()["id"]

    # Non-member blocked from accessing org via X-Organization-ID
    non_member_req = client.get(
        "/api/v1/accounts",
        headers={**viewer["headers"], "X-Organization-ID": org_id},
    )
    assert non_member_req.status_code == 403

    # Upgrade team_org to 'pro' so max_members=5 allows adding team members (free plan max_members=1)
    from app.core.database import SessionLocal
    from app.models.subscription import Subscription

    s = SessionLocal()
    try:
        sub = s.query(Subscription).filter(Subscription.organization_id == uuid.UUID(org_id)).first()
        sub.plan = "pro"
        s.commit()
    finally:
        s.close()

    # Add viewer to team_org
    add_res = client.post(
        f"/api/v1/organizations/{org_id}/members",
        json={"email": viewer["email"], "role": "viewer"},
        headers={**owner["headers"], "X-Organization-ID": org_id},
    )
    assert add_res.status_code == 201

    # Viewer can read accounts, cannot create account or checkout
    assert (
        client.get("/api/v1/accounts", headers={**viewer["headers"], "X-Organization-ID": org_id}).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/accounts",
            json={"name": "Denied", "account_type": "savings", "balance": "0.00", "currency": "INR"},
            headers={**viewer["headers"], "X-Organization-ID": org_id},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/billing/checkout",
            json={"plan": "pro", "success_url": "https://x.com/ok", "cancel_url": "https://x.com/cancel"},
            headers={**viewer["headers"], "X-Organization-ID": org_id},
        ).status_code
        == 403
    )

    # Promote viewer to admin -> can create account, still cannot manage billing
    patch_res = client.patch(
        f"/api/v1/organizations/{org_id}/members/{viewer['user']['id']}",
        json={"role": "admin"},
        headers={**owner["headers"], "X-Organization-ID": org_id},
    )
    assert patch_res.status_code == 200
    assert (
        client.post(
            "/api/v1/accounts",
            json={"name": "Admin Acc", "account_type": "savings", "balance": "100.00", "currency": "INR"},
            headers={**viewer["headers"], "X-Organization-ID": org_id},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/billing/checkout",
            json={"plan": "pro", "success_url": "https://x.com/ok", "cancel_url": "https://x.com/cancel"},
            headers={**viewer["headers"], "X-Organization-ID": org_id},
        ).status_code
        == 403
    )


def test_c3_c4_c6_stripe_webhooks_and_quota_enforcement(monkeypatch):
    owner = _register_user("quota")
    orgs = client.get("/api/v1/organizations", headers=owner["headers"]).json()
    org_id = orgs[0]["id"]

    # Free plan allows 5 accounts; 6th returns 402 Payment Required
    for i in range(5):
        r = client.post(
            "/api/v1/accounts",
            json={"name": f"Free {i}", "account_type": "savings", "balance": "10.00", "currency": "INR"},
            headers=owner["headers"],
        )
        assert r.status_code == 201

    r6 = client.post(
        "/api/v1/accounts",
        json={"name": "Free 6", "account_type": "savings", "balance": "10.00", "currency": "INR"},
        headers=owner["headers"],
    )
    assert r6.status_code == 402

    # Stripe webhook fails closed without secret in production
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", None)
    assert client.post("/api/v1/webhooks/stripe", json={"id": "evt_1", "type": "ping"}).status_code == 503

    # Configure Stripe secret & pro price, send signed customer.subscription.updated
    wh_secret = "whsec_test_stripe_secret_12345"
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", wh_secret)
    monkeypatch.setattr(settings, "STRIPE_PRICE_PRO", "price_pro_monthly")

    evt_payload = {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": f"sub_{uuid.uuid4().hex[:8]}",
                "customer": f"cus_{uuid.uuid4().hex[:8]}",
                "status": "active",
                "metadata": {"organization_id": org_id},
                "items": {"data": [{"price": {"id": "price_pro_monthly"}}]},
                "current_period_end": int(time.time()) + 86400 * 30,
            }
        },
    }
    raw = json.dumps(evt_payload).encode("utf-8")
    sig = _sign_stripe(raw, wh_secret)

    # Invalid signature rejected
    assert (
        client.post(
            "/api/v1/webhooks/stripe",
            content=raw,
            headers={"Content-Type": "application/json", "Stripe-Signature": "t=1,v1=bad"},
        ).status_code
        == 401
    )

    # Valid signature upgrades plan to pro
    ok = client.post(
        "/api/v1/webhooks/stripe",
        content=raw,
        headers={"Content-Type": "application/json", "Stripe-Signature": sig},
    )
    assert ok.status_code == 200
    assert ok.json()["received"] == "ok"

    # Duplicate event idempotently skipped
    dup = client.post(
        "/api/v1/webhooks/stripe",
        content=raw,
        headers={"Content-Type": "application/json", "Stripe-Signature": sig},
    )
    assert dup.status_code == 200
    assert dup.json()["received"] == "duplicate"

    sub = client.get("/api/v1/billing/subscription", headers=owner["headers"]).json()
    assert sub["plan"] == "pro"

    # 6th account now succeeds on pro plan
    r6_ok = client.post(
        "/api/v1/accounts",
        json={"name": "Pro 6", "account_type": "savings", "balance": "10.00", "currency": "INR"},
        headers=owner["headers"],
    )
    assert r6_ok.status_code == 201

    usage = client.get("/api/v1/billing/usage", headers=owner["headers"]).json()
    assert usage["plan"] == "pro"
    assert usage["usage"]["accounts"] == 6


def test_c5_c7_async_import_and_scheduled_jobs(db, monkeypatch):
    owner = _register_user("worker")
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Async Sav", "account_type": "savings", "balance": "2000.00", "currency": "INR"},
        headers=owner["headers"],
    ).json()

    csv_bytes = b"Date,Description,Amount\n2026-02-01,Internet,-500.00\n"
    async_res = client.post(
        "/api/v1/imports/bank-statement/async",
        files={"file": ("async.csv", csv_bytes, "text/csv")},
        data={"account_id": acc["id"], "duplicate_policy": "skip_duplicates"},
        headers=owner["headers"],
    )
    assert async_res.status_code == 202
    assert async_res.headers.get("Retry-After") == "2"
    upload_id = async_res.json()["upload_id"]

    job = client.get(f"/api/v1/imports/bank-statement/jobs/{upload_id}", headers=owner["headers"]).json()
    assert job["status"] == "completed"
    assert job["imported_rows"] == 1

    # Create 1 auto_post due bill and 1 upcoming reminder bill
    user_id = uuid.UUID(owner["user"]["id"])
    today = date.today()
    b_auto = RecurringBill(
        id=uuid.uuid4(),
        user_id=user_id,
        account_id=uuid.UUID(acc["id"]),
        name="Auto Gym",
        category="bills",
        amount=Decimal("200.00"),
        frequency="monthly",
        start_date=today,
        next_due_date=today,
        status="active",
        auto_post=True,
        reminder_days_before=3,
    )
    b_remind = RecurringBill(
        id=uuid.uuid4(),
        user_id=user_id,
        account_id=uuid.UUID(acc["id"]),
        name="Water Bill",
        category="bills",
        amount=Decimal("100.00"),
        frequency="monthly",
        start_date=today + timedelta(days=2),
        next_due_date=today + timedelta(days=2),
        status="active",
        auto_post=False,
        reminder_days_before=3,
    )
    db.add_all([b_auto, b_remind])
    db.commit()

    # Cron endpoint requires valid CRON_SECRET
    monkeypatch.setattr(settings, "CRON_SECRET", "cron_secret_test")
    assert client.post("/api/v1/internal/cron/run-scheduled", headers={"Authorization": "Bearer wrong"}).status_code == 401

    cron_res = client.post("/api/v1/internal/cron/run-scheduled", headers={"Authorization": "Bearer cron_secret_test"})
    assert cron_res.status_code == 200
    assert cron_res.json()["auto_posted"] >= 1
    assert cron_res.json()["notifications_created"] >= 1

    # Second run is idempotent (no duplicate notifications)
    db.expire_all()
    notifs_before = db.query(Notification).filter(Notification.user_id == user_id).count()
    SchedulerService.process_due_recurring_bills(db, today=today)
    notifs_after = db.query(Notification).filter(Notification.user_id == user_id).count()
    assert notifs_before == notifs_after
