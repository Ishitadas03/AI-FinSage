"""
Multi-Tenant Organization & Membership Service (Phase C1/C2).
"""
import re
from typing import Optional
import uuid
from sqlalchemy.orm import Session

from app.models.organization import Membership, Organization
from app.models.subscription import Subscription
from app.models.user import User


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:60]}-{uuid.uuid4().hex[:8]}"


def ensure_personal_organization(db: Session, user: User) -> Membership:
    """
    Ensure the user belongs to at least one Organization (creating a personal
    default workspace + free subscription if none exists).
    """
    membership = (
        db.query(Membership)
        .join(Organization, Organization.id == Membership.organization_id)
        .filter(Membership.user_id == user.id)
        .order_by(Organization.is_personal.desc(), Membership.created_at.asc())
        .first()
    )
    if membership is not None:
        return membership

    org = Organization(
        id=uuid.uuid4(),
        name=f"{user.full_name}'s Workspace"[:255],
        slug=_slugify(user.full_name or "personal"),
        is_personal=True,
    )
    db.add(org)
    db.flush()

    membership = Membership(
        id=uuid.uuid4(),
        user_id=user.id,
        organization_id=org.id,
        role="owner",
    )
    db.add(membership)

    sub = Subscription(
        id=uuid.uuid4(),
        organization_id=org.id,
        plan="free",
        status="active",
    )
    db.add(sub)
    db.flush()
    return membership


def set_pg_tenant_context(db: Session, organization_id: Optional[uuid.UUID]) -> None:
    """Bind PostgreSQL session-local tenant variable for RLS policies."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        val = str(organization_id) if organization_id else ""
        db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": val})
