from datetime import datetime
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_membership
from app.core.database import get_db
from app.models.organization import Membership
from app.models.support_ticket import SupportTicket

router = APIRouter(prefix="/support", tags=["Support Desk"])


class SupportTicketCreate(BaseModel):
    subject: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="General", max_length=80)
    message: str = Field(..., min_length=5, max_length=4000)


class SupportTicketResponse(BaseModel):
    id: uuid.UUID
    ticket_number: str
    subject: str
    category: str
    message: str
    status: str
    created_at: datetime


@router.get("/tickets", response_model=List[SupportTicketResponse])
def list_support_tickets(
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SupportTicket)
        .filter(SupportTicket.organization_id == membership.organization_id)
        .order_by(SupportTicket.created_at.desc())
        .all()
    )
    return [
        SupportTicketResponse(
            id=r.id,
            ticket_number=r.ticket_number,
            subject=r.subject,
            category=r.category,
            message=r.message,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/tickets", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreate,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
):
    ticket_number = f"FS-{uuid.uuid4().hex[:6].upper()}"
    ticket = SupportTicket(
        user_id=membership.user_id,
        organization_id=membership.organization_id,
        ticket_number=ticket_number,
        subject=payload.subject.strip(),
        category=payload.category.strip(),
        message=payload.message.strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return SupportTicketResponse(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        subject=ticket.subject,
        category=ticket.category,
        message=ticket.message,
        status=ticket.status,
        created_at=ticket.created_at,
    )
