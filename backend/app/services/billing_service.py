"""
Stripe Subscription Billing & Webhook Service (Phase C3/C4).
"""
from datetime import datetime, timezone
import hashlib
import hmac
import time
from typing import Any, Optional
import uuid

from fastapi import HTTPException, status
import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.organization import Organization
from app.models.subscription import Subscription
from app.models.webhook_event import WebhookEvent

ALLOWED_STRIPE_SUBSCRIPTION_STATES = {
    "trialing": "trialing",
    "active": "active",
    "past_due": "past_due",
    "unpaid": "past_due",
    "paused": "inactive",
    "incomplete": "inactive",
    "incomplete_expired": "inactive",
    "canceled": "cancelled",
}

STRIPE_MAX_TOLERANCE_SECONDS = 300


def verify_stripe_signature(raw_body: bytes, sig_header: str, secret: str) -> bool:
    """Verify Stripe-Signature header (`t=...,v1=...`) with timestamp tolerance."""
    if not sig_header or not secret:
        return False
    parts = {}
    v1_sigs = []
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            k, v = k.strip(), v.strip()
            if k == "t":
                parts["t"] = v
            elif k == "v1":
                v1_sigs.append(v)

    if "t" not in parts or not v1_sigs:
        return False
    try:
        ts = int(parts["t"])
    except ValueError:
        return False
    if abs(time.time() - ts) > STRIPE_MAX_TOLERANCE_SECONDS:
        return False

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in v1_sigs)


class BillingService:
    @staticmethod
    def get_or_create_subscription(db: Session, organization_id: uuid.UUID) -> Subscription:
        sub = db.query(Subscription).filter(Subscription.organization_id == organization_id).first()
        if sub is None:
            sub = Subscription(
                id=uuid.uuid4(),
                organization_id=organization_id,
                plan="free",
                status="active",
            )
            db.add(sub)
            db.commit()
            db.refresh(sub)
        return sub

    @staticmethod
    def create_checkout_session(
        db: Session,
        *,
        organization_id: uuid.UUID,
        plan: str,
        success_url: str,
        cancel_url: str,
    ) -> dict[str, str]:
        if not settings.STRIPE_SECRET_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Stripe billing is not configured.",
            )
        price_id = settings.STRIPE_PRICE_PRO if plan == "pro" else settings.STRIPE_PRICE_BUSINESS
        if not price_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stripe price ID for plan '{plan}' is not configured.",
            )
        sub = BillingService.get_or_create_subscription(db, organization_id)
        form_data = {
            "mode": "subscription",
            "success_url": success_url,
            "cancel_url": cancel_url,
            "client_reference_id": str(organization_id),
            "metadata[organization_id]": str(organization_id),
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
        }
        if sub.stripe_customer_id:
            form_data["customer"] = sub.stripe_customer_id

        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                data=form_data,
                auth=(settings.STRIPE_SECRET_KEY, ""),
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Stripe checkout session.",
            )
        body = resp.json()
        return {"checkout_url": body["url"], "session_id": body["id"]}

    @staticmethod
    def create_portal_session(
        db: Session,
        *,
        organization_id: uuid.UUID,
        return_url: str,
    ) -> dict[str, str]:
        if not settings.STRIPE_SECRET_KEY:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Stripe billing is not configured.",
            )
        sub = BillingService.get_or_create_subscription(db, organization_id)
        if not sub.stripe_customer_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization has no active Stripe customer record.",
            )
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                "https://api.stripe.com/v1/billing_portal/sessions",
                data={"customer": sub.stripe_customer_id, "return_url": return_url},
                auth=(settings.STRIPE_SECRET_KEY, ""),
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create Stripe billing portal session.",
            )
        body = resp.json()
        return {"portal_url": body["url"]}

    @staticmethod
    def process_stripe_event(db: Session, event: dict[str, Any]) -> bool:
        """
        Process a verified Stripe webhook event atomically with ON CONFLICT DO NOTHING
        deduplication in webhook_events. Returns False if duplicate.
        """
        event_id = str(event["id"])
        event_type = str(event["type"])

        dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
        insert_fn = sqlite_insert if dialect_name == "sqlite" else pg_insert
        stmt = (
            insert_fn(WebhookEvent)
            .values(
                id=uuid.uuid4(),
                provider="stripe",
                event_id=event_id,
                event_type=event_type,
                processed_at=datetime.now(timezone.utc),
            )
            .on_conflict_do_nothing(index_elements=["provider", "event_id"])
            .returning(WebhookEvent.id)
        )
        inserted_id = db.scalar(stmt)
        if inserted_id is None:
            return False

        obj = dict((event.get("data") or {}).get("object") or {})
        metadata = obj.get("metadata") or {}
        org_id_raw = metadata.get("organization_id") or obj.get("client_reference_id")
        customer_id = obj.get("customer")

        org_id: Optional[uuid.UUID] = None
        if org_id_raw:
            try:
                org_id = uuid.UUID(str(org_id_raw))
            except ValueError:
                org_id = None
        elif customer_id:
            sub_match = (
                db.query(Subscription)
                .filter(Subscription.stripe_customer_id == str(customer_id))
                .first()
            )
            if sub_match:
                org_id = sub_match.organization_id

        if org_id is not None:
            sub = (
                db.query(Subscription)
                .filter(Subscription.organization_id == org_id)
                .with_for_update()
                .first()
            )
            if sub is None:
                sub = Subscription(id=uuid.uuid4(), organization_id=org_id, plan="free", status="active")
                db.add(sub)
                db.flush()

            if event_type == "checkout.session.completed":
                if customer_id:
                    sub.stripe_customer_id = str(customer_id)
                if obj.get("subscription"):
                    sub.stripe_subscription_id = str(obj["subscription"])
                sub.status = "active"
                org = db.get(Organization, org_id)
                if org and customer_id:
                    org.stripe_customer_id = str(customer_id)
            elif event_type.startswith("customer.subscription."):
                if obj.get("id"):
                    sub.stripe_subscription_id = str(obj["id"])
                if customer_id:
                    sub.stripe_customer_id = str(customer_id)
                if event_type == "customer.subscription.deleted":
                    sub.status = "cancelled"
                    sub.plan = "free"
                else:
                    raw_status = str(obj.get("status", "inactive"))
                    sub.status = ALLOWED_STRIPE_SUBSCRIPTION_STATES.get(raw_status, "inactive")

                items = ((obj.get("items") or {}).get("data") or [])
                if items:
                    price_id = (items[0].get("price") or {}).get("id")
                    if price_id and price_id == settings.STRIPE_PRICE_PRO:
                        sub.plan = "pro"
                    elif price_id and price_id == settings.STRIPE_PRICE_BUSINESS:
                        sub.plan = "business"

                period_end = obj.get("current_period_end")
                if isinstance(period_end, (int, float)):
                    sub.current_period_end = datetime.fromtimestamp(period_end, tz=timezone.utc)
            elif event_type == "invoice.payment_failed":
                sub.status = "past_due"

        db.commit()
        return True
