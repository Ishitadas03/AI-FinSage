from datetime import datetime
from typing import Any, Dict, Optional
import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_membership, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models.organization import Membership
from app.services.billing_service import BillingService
from app.services.usage_service import UsageService

router = APIRouter(prefix="/billing", tags=["Billing"])


class SubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    plan: str
    status: str
    current_period_end: Optional[datetime] = None


class CheckoutRequest(BaseModel):
    plan: str = Field(..., pattern="^(pro|business)$")
    success_url: str
    cancel_url: str


class PortalRequest(BaseModel):
    return_url: str


@router.get("/subscription", response_model=SubscriptionRead)
def get_subscription(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    return BillingService.get_or_create_subscription(db, membership.organization_id)


@router.get("/usage")
def get_usage(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return UsageService.get_usage_summary(db, membership.organization_id)


@router.post("/checkout", status_code=status.HTTP_200_OK)
def create_checkout(
    payload: CheckoutRequest,
    membership: Membership = Depends(require_permission(Permission.BILLING_MANAGE)),
    db: Session = Depends(get_db),
):
    return BillingService.create_checkout_session(
        db,
        organization_id=membership.organization_id,
        plan=payload.plan,
        success_url=payload.success_url,
        cancel_url=payload.cancel_url,
    )


@router.post("/portal", status_code=status.HTTP_200_OK)
def create_portal(
    payload: PortalRequest,
    membership: Membership = Depends(require_permission(Permission.BILLING_MANAGE)),
    db: Session = Depends(get_db),
):
    return BillingService.create_portal_session(
        db,
        organization_id=membership.organization_id,
        return_url=payload.return_url,
    )
