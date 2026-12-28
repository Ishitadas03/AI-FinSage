from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.journal import JournalEntryRead, TrialBalanceResponse
from app.services.journal_service import JournalService

router = APIRouter(prefix="/ledger", tags=["Ledger"])


@router.get(
    "/entries",
    response_model=List[JournalEntryRead],
    status_code=status.HTTP_200_OK,
    summary="List Immutable Double-Entry Journal Entries",
)
def list_journal_entries(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JournalService.list_entries(
        db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/trial-balance",
    response_model=TrialBalanceResponse,
    status_code=status.HTTP_200_OK,
    summary="Get User Double-Entry Trial Balance",
)
def get_trial_balance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JournalService.get_trial_balance(db, user_id=current_user.id)


@router.post(
    "/entries/{entry_id}/reverse",
    response_model=JournalEntryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Reverse a Posted Journal Entry",
)
def reverse_journal_entry(
    entry_id: uuid.UUID,
    reason: Optional[str] = Query(None, max_length=255),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reversal = JournalService.reverse_entry(
        db,
        user_id=current_user.id,
        entry_id=entry_id,
        reason=reason,
    )
    db.commit()
    db.refresh(reversal)
    return reversal
