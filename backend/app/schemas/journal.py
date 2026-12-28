from datetime import datetime
from decimal import Decimal
from typing import List, Optional
import uuid
from pydantic import BaseModel, ConfigDict


class JournalLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entry_id: uuid.UUID
    line_no: int
    account_id: Optional[uuid.UUID] = None
    contra_account_type: Optional[str] = None
    direction: str
    amount: Decimal
    signed_amount: Decimal
    created_at: datetime


class JournalEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    transaction_id: Optional[uuid.UUID] = None
    reverses_entry_id: Optional[uuid.UUID] = None
    entry_date: datetime
    description: str
    reference: Optional[str] = None
    status: str
    currency: str
    created_at: datetime
    lines: List[JournalLineRead] = []


class TrialBalanceResponse(BaseModel):
    user_id: uuid.UUID
    total_debits: Decimal
    total_credits: Decimal
    net_balance: Decimal
    is_balanced: bool
    entry_count: int
