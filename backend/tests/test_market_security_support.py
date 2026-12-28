from datetime import datetime, timezone
from decimal import Decimal
import uuid

from app.core.security import create_access_token
from app.models.account import Account
from app.models.transaction import Transaction
from app.services.organization_service import ensure_personal_organization


def _auth_header(user):
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def test_market_holdings_crud_and_summary(client, db, test_user):
    headers = _auth_header(test_user)

    # Empty initially
    res = client.get("/api/v1/market/holdings", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["holdings"] == []
    assert data["total_value"] == 0.0

    # Create holding
    create_res = client.post(
        "/api/v1/market/holdings",
        json={
            "symbol": "niftybees",
            "name": "Nippon India Nifty 50 BeES",
            "asset_class": "Mutual Funds",
            "quantity": 100,
            "avg_buy_price": 240.0,
            "current_price": 265.0,
            "previous_close_price": 260.0,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["symbol"] == "NIFTYBEES"
    assert created["invested_value"] == 24000.0
    assert created["current_value"] == 26500.0
    assert created["pnl"] == 2500.0
    assert created["day_change"] == 500.0

    # Summary reflects real DB holdings
    list_res = client.get("/api/v1/market/holdings", headers=headers)
    assert list_res.status_code == 200
    summary = list_res.json()
    assert len(summary["holdings"]) == 1
    assert summary["total_invested"] == 24000.0
    assert summary["total_value"] == 26500.0
    assert summary["allocation"][0]["name"] == "Mutual Funds"
    assert summary["allocation"][0]["percentage"] == 100.0

    # Delete holding
    del_res = client.delete(f"/api/v1/market/holdings/{created['id']}", headers=headers)
    assert del_res.status_code == 204
    assert client.get("/api/v1/market/holdings", headers=headers).json()["holdings"] == []


def test_security_scan_and_resolve_alerts(client, db, test_user):
    headers = _auth_header(test_user)
    membership = ensure_personal_organization(db, test_user)

    acc = Account(
        id=uuid.uuid4(),
        user_id=test_user.id,
        organization_id=membership.organization_id,
        name="Primary Bank",
        account_type="checking",
        balance=Decimal("100000.00"),
        currency="INR",
    )
    db.add(acc)
    db.flush()

    tx = Transaction(
        id=uuid.uuid4(),
        user_id=test_user.id,
        organization_id=membership.organization_id,
        account_id=acc.id,
        amount=Decimal("25000.00"),
        transaction_type="expense",
        merchant="Urgent KYC Update Lottery",
        description="Click link to claim prize",
        transaction_date=datetime.now(timezone.utc),
    )
    db.add(tx)
    db.commit()

    scan_res = client.post("/api/v1/security/scan", headers=headers)
    assert scan_res.status_code == 200
    scan_data = scan_res.json()
    assert scan_data["new_alerts_created"] == 1
    assert scan_data["overview"]["pending_count"] == 1
    alert_id = scan_data["overview"]["alerts"][0]["id"]

    # Re-scanning should not duplicate
    rescan = client.post("/api/v1/security/scan", headers=headers).json()
    assert rescan["new_alerts_created"] == 0

    # Resolve as safe
    resolve_res = client.post(
        f"/api/v1/security/alerts/{alert_id}/resolve",
        json={"status": "safe", "resolution_note": "Verified by user"},
        headers=headers,
    )
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "safe"

    overview = client.get("/api/v1/security/alerts", headers=headers).json()
    assert overview["pending_count"] == 0
    assert overview["safe_count"] == 1
    assert overview["security_score"] == 100


def test_support_tickets_create_and_list(client, test_user):
    headers = _auth_header(test_user)

    create_res = client.post(
        "/api/v1/support/tickets",
        json={
            "subject": "CSV import column mapping",
            "category": "Account & Banking",
            "message": "How do I map HDFC date formats?",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["ticket_number"].startswith("FS-")
    assert created["status"] == "open"

    list_res = client.get("/api/v1/support/tickets", headers=headers)
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 1
    assert items[0]["ticket_number"] == created["ticket_number"]
