from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_membership
from app.core.database import get_db
from app.models.organization import Membership
from app.models.security_alert import SecurityAlert
from app.models.transaction import Transaction

router = APIRouter(prefix="/security", tags=["Scam Shield & Security"])

SUSPICIOUS_KEYWORDS = (
    "lottery",
    "prize",
    "jackpot",
    "airdrop",
    "kyc update",
    "urgent verify",
    "unknown wire",
    "otp",
)


class SecurityAlertResponse(BaseModel):
    id: uuid.UUID
    transaction_id: Optional[uuid.UUID] = None
    title: str
    merchant: str
    amount: float
    risk_score: int
    severity: str
    reason: str
    status: str
    resolution_note: Optional[str] = None
    detected_at: datetime
    resolved_at: Optional[datetime] = None


class SecurityAlertsOverviewResponse(BaseModel):
    alerts: List[SecurityAlertResponse]
    security_score: int
    pending_count: int
    safe_count: int
    reported_count: int


class ResolveAlertRequest(BaseModel):
    status: str = Field(..., pattern="^(safe|reported)$")
    resolution_note: Optional[str] = Field(default=None, max_length=500)


class ScanSummaryResponse(BaseModel):
    scanned_transactions: int
    new_alerts_created: int
    overview: SecurityAlertsOverviewResponse


def _serialize_alert(a: SecurityAlert) -> SecurityAlertResponse:
    return SecurityAlertResponse(
        id=a.id,
        transaction_id=a.transaction_id,
        title=a.title,
        merchant=a.merchant,
        amount=float(a.amount),
        risk_score=a.risk_score,
        severity=a.severity,
        reason=a.reason,
        status=a.status,
        resolution_note=a.resolution_note,
        detected_at=a.detected_at,
        resolved_at=a.resolved_at,
    )


def _build_overview(db: Session, organization_id: uuid.UUID) -> SecurityAlertsOverviewResponse:
    alerts = (
        db.query(SecurityAlert)
        .filter(SecurityAlert.organization_id == organization_id)
        .order_by(SecurityAlert.detected_at.desc())
        .all()
    )
    pending = [a for a in alerts if a.status == "pending"]
    safe_count = sum(1 for a in alerts if a.status == "safe")
    reported_count = sum(1 for a in alerts if a.status == "reported")
    penalty = sum(30 if a.risk_score >= 75 else 15 for a in pending)
    score = max(10, 100 - penalty)

    return SecurityAlertsOverviewResponse(
        alerts=[_serialize_alert(a) for a in alerts],
        security_score=score,
        pending_count=len(pending),
        safe_count=safe_count,
        reported_count=reported_count,
    )


@router.get("/alerts", response_model=SecurityAlertsOverviewResponse)
def list_security_alerts(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return _build_overview(db, membership.organization_id)


@router.post("/scan", response_model=ScanSummaryResponse)
def scan_transactions_for_anomalies(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.organization_id == membership.organization_id,
            Transaction.transaction_type == "expense",
        )
        .order_by(Transaction.transaction_date.desc())
        .limit(500)
        .all()
    )

    existing_tx_ids = {
        row[0]
        for row in db.query(SecurityAlert.transaction_id)
        .filter(
            SecurityAlert.organization_id == membership.organization_id,
            SecurityAlert.transaction_id.isnot(None),
        )
        .all()
    }

    amounts = [Decimal(str(t.amount)) for t in txs if Decimal(str(t.amount)) > 0]
    avg_amount = (sum(amounts) / len(amounts)) if amounts else Decimal("0.00")

    seen_merchant_windows: dict[tuple[str, str], datetime] = {}
    created = 0

    for tx in txs:
        if tx.id in existing_tx_ids:
            continue

        amt = Decimal(str(tx.amount))
        merchant = (tx.merchant or tx.description or "Unknown Merchant").strip()
        text_blob = f"{tx.merchant or ''} {tx.description or ''}".lower()

        reasons: list[str] = []
        risk_score = 0

        if any(kw in text_blob for kw in SUSPICIOUS_KEYWORDS):
            reasons.append("Matches high-risk phishing/fraud keyword pattern.")
            risk_score = max(risk_score, 85)

        if avg_amount > 0 and amt >= avg_amount * Decimal("3") and amt >= Decimal("10000"):
            reasons.append(
                f"Amount ({amt:,.2f}) is >= 3x your average expense ({avg_amount:,.2f})."
            )
            risk_score = max(risk_score, 72)

        key = (merchant.lower(), f"{amt:.2f}")
        prev_time = seen_merchant_windows.get(key)
        if prev_time and abs((prev_time - tx.transaction_date).total_seconds()) <= 86400:
            reasons.append("Rapid duplicate-amount debit to the same merchant within 24 hours.")
            risk_score = max(risk_score, 78)
        seen_merchant_windows[key] = tx.transaction_date

        if reasons:
            severity = "critical" if risk_score >= 85 else "high" if risk_score >= 70 else "medium"
            alert = SecurityAlert(
                user_id=membership.user_id,
                organization_id=membership.organization_id,
                transaction_id=tx.id,
                title=f"Unusual Debit: {merchant[:80]}",
                merchant=merchant[:200],
                amount=amt,
                risk_score=risk_score,
                severity=severity,
                reason=" ".join(reasons),
                status="pending",
            )
            db.add(alert)
            created += 1

    if created > 0:
        db.commit()

    return ScanSummaryResponse(
        scanned_transactions=len(txs),
        new_alerts_created=created,
        overview=_build_overview(db, membership.organization_id),
    )


@router.post("/alerts/{alert_id}/resolve", response_model=SecurityAlertResponse)
def resolve_security_alert(
    alert_id: uuid.UUID,
    payload: ResolveAlertRequest,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    alert = (
        db.query(SecurityAlert)
        .filter(
            SecurityAlert.id == alert_id,
            SecurityAlert.organization_id == membership.organization_id,
        )
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Security alert not found.")

    alert.status = payload.status
    alert.resolution_note = payload.resolution_note
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return _serialize_alert(alert)
