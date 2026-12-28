from typing import List
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_membership, get_current_user, require_permission
from app.core.database import get_db
from app.core.permissions import Permission
from app.models.organization import Membership, Organization
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.organization import (
    MembershipAddRequest,
    MembershipRead,
    MembershipUpdateRequest,
    OrganizationCreate,
    OrganizationRead,
)
from app.services.organization_service import _slugify, ensure_personal_organization
from app.services.usage_service import UsageService

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.get("", response_model=List[OrganizationRead])
def list_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    memberships = (
        db.query(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .filter(Membership.user_id == current_user.id)
        .order_by(Organization.is_personal.desc(), Organization.created_at.asc())
        .all()
    )
    if not memberships:
        m = ensure_personal_organization(db, current_user)
        db.commit()
        org = db.get(Organization, m.organization_id)
        return [
            OrganizationRead(
                id=org.id,
                name=org.name,
                slug=org.slug,
                is_personal=org.is_personal,
                created_at=org.created_at,
                role=m.role,
            )
        ]
    return [
        OrganizationRead(
            id=org.id,
            name=org.name,
            slug=org.slug,
            is_personal=org.is_personal,
            created_at=org.created_at,
            role=m.role,
        )
        for m, org in memberships
    ]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = Organization(
        id=uuid.uuid4(),
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        is_personal=False,
    )
    db.add(org)
    db.flush()
    m = Membership(
        id=uuid.uuid4(),
        user_id=current_user.id,
        organization_id=org.id,
        role="owner",
    )
    db.add(m)
    db.add(Subscription(id=uuid.uuid4(), organization_id=org.id, plan="free", status="active"))
    db.commit()
    db.refresh(org)
    return OrganizationRead(
        id=org.id,
        name=org.name,
        slug=org.slug,
        is_personal=org.is_personal,
        created_at=org.created_at,
        role="owner",
    )


@router.get("/{org_id}/members", response_model=List[MembershipRead])
def list_members(
    org_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    if membership.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-organization access denied.")
    rows = (
        db.query(Membership, User)
        .join(User, User.id == Membership.user_id)
        .filter(Membership.organization_id == org_id)
        .all()
    )
    return [
        MembershipRead(
            id=m.id,
            user_id=m.user_id,
            organization_id=m.organization_id,
            role=m.role,
            email=u.email,
            full_name=u.full_name,
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/{org_id}/members", response_model=MembershipRead, status_code=status.HTTP_201_CREATED)
def add_member(
    org_id: uuid.UUID,
    payload: MembershipAddRequest,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    if membership.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-organization access denied.")
    UsageService.check_member_quota(db, org_id)

    target_user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User with that email not found.")

    existing = (
        db.query(Membership)
        .filter(Membership.user_id == target_user.id, Membership.organization_id == org_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member of this organization.")

    new_m = Membership(
        id=uuid.uuid4(),
        user_id=target_user.id,
        organization_id=org_id,
        role=payload.role,
    )
    db.add(new_m)
    db.commit()
    db.refresh(new_m)
    return MembershipRead(
        id=new_m.id,
        user_id=new_m.user_id,
        organization_id=new_m.organization_id,
        role=new_m.role,
        email=target_user.email,
        full_name=target_user.full_name,
        created_at=new_m.created_at,
    )


@router.patch("/{org_id}/members/{target_user_id}", response_model=MembershipRead)
def update_member_role(
    org_id: uuid.UUID,
    target_user_id: uuid.UUID,
    payload: MembershipUpdateRequest,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    if membership.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-organization access denied.")
    target = (
        db.query(Membership)
        .filter(Membership.organization_id == org_id, Membership.user_id == target_user_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")
    target.role = payload.role
    db.commit()
    db.refresh(target)
    u = db.get(User, target_user_id)
    return MembershipRead(
        id=target.id,
        user_id=target.user_id,
        organization_id=target.organization_id,
        role=target.role,
        email=u.email if u else None,
        full_name=u.full_name if u else None,
        created_at=target.created_at,
    )


@router.delete("/{org_id}/members/{target_user_id}", response_model=MessageResponse)
def remove_member(
    org_id: uuid.UUID,
    target_user_id: uuid.UUID,
    membership: Membership = Depends(require_permission(Permission.MEMBERS_MANAGE)),
    db: Session = Depends(get_db),
):
    if membership.organization_id != org_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-organization access denied.")
    target = (
        db.query(Membership)
        .filter(Membership.organization_id == org_id, Membership.user_id == target_user_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found.")
    if target.role == "owner":
        owners = db.query(Membership).filter(Membership.organization_id == org_id, Membership.role == "owner").count()
        if owners <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove the last owner.")
    db.delete(target)
    db.commit()
    return MessageResponse(message="Member removed.")
