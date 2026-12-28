"""
Double-Entry Journal Service (Phase B1).

Creates balanced, immutable JournalEntry + JournalLine records for every financial
transaction (income, expense, transfer), supports reversal entries instead of
mutating/deleting posted entries, and verifies trial balance invariants.
"""
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session, selectinload

from app.models.journal import JournalEntry, JournalLine
from app.models.transaction import Transaction


def _quantize_money(value: Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class JournalService:
    @staticmethod
    def _check_deferred_constraints_if_postgres(db: Session) -> None:
        """Force PostgreSQL DEFERRABLE INITIALLY DEFERRED triggers to validate immediately."""
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            db.execute(text("SET CONSTRAINTS ALL DEFERRED"))

    @staticmethod
    def post_entry(
        db: Session,
        *,
        user_id: uuid.UUID,
        entry_date: datetime,
        description: str,
        lines_spec: List[dict],
        transaction_id: Optional[uuid.UUID] = None,
        reference: Optional[str] = None,
        currency: str = "INR",
        reverses_entry_id: Optional[uuid.UUID] = None,
    ) -> JournalEntry:
        """
        Validate and persist a balanced JournalEntry with >= 2 JournalLines.
        Each item in lines_spec must have:
          - direction: 'debit' | 'credit'
          - amount: Decimal (> 0)
          - account_id: Optional[uuid.UUID]
          - contra_account_type: Optional[str] ('income' | 'expense' | 'equity')
        """
        if len(lines_spec) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A double-entry journal posting requires at least 2 lines.",
            )

        signed_sum = Decimal("0.00")
        built_lines: List[JournalLine] = []

        for idx, spec in enumerate(lines_spec, start=1):
            direction = spec["direction"]
            if direction not in ("debit", "credit"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid journal line direction '{direction}'.",
                )
            amount = _quantize_money(spec["amount"])
            if amount <= Decimal("0.00"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Journal line amount must be greater than 0.00.",
                )
            account_id = spec.get("account_id")
            contra_type = spec.get("contra_account_type")
            if (account_id is None) == (contra_type is None):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Each journal line must reference either account_id or contra_account_type.",
                )

            signed_amount = amount if direction == "debit" else -amount
            signed_sum += signed_amount

            built_lines.append(
                JournalLine(
                    id=uuid.uuid4(),
                    line_no=idx,
                    account_id=account_id,
                    contra_account_type=contra_type,
                    direction=direction,
                    amount=amount,
                    signed_amount=signed_amount,
                )
            )

        if signed_sum != Decimal("0.00"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unbalanced journal entry: debits and credits must sum to 0.00 (got {signed_sum}).",
            )

        entry = JournalEntry(
            id=uuid.uuid4(),
            user_id=user_id,
            transaction_id=transaction_id,
            reverses_entry_id=reverses_entry_id,
            entry_date=entry_date,
            description=(description or "Financial Transaction")[:500],
            reference=reference[:255] if reference else None,
            status="posted",
            currency=currency.upper()[:3],
            lines=built_lines,
        )
        db.add(entry)
        db.flush()
        JournalService._check_deferred_constraints_if_postgres(db)
        return entry

    @staticmethod
    def build_lines_for_transaction(tx: Transaction) -> List[dict]:
        """Build balanced debit/credit lines for an income, expense, or transfer Transaction."""
        amount = _quantize_money(tx.amount)
        if tx.transaction_type == "income":
            return [
                {"account_id": tx.account_id, "contra_account_type": None, "direction": "debit", "amount": amount},
                {"account_id": None, "contra_account_type": "income", "direction": "credit", "amount": amount},
            ]
        elif tx.transaction_type == "expense":
            return [
                {"account_id": None, "contra_account_type": "expense", "direction": "debit", "amount": amount},
                {"account_id": tx.account_id, "contra_account_type": None, "direction": "credit", "amount": amount},
            ]
        elif tx.transaction_type == "transfer":
            if not tx.destination_account_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Transfer transaction requires destination_account_id for balanced posting.",
                )
            return [
                {
                    "account_id": tx.destination_account_id,
                    "contra_account_type": None,
                    "direction": "debit",
                    "amount": amount,
                },
                {
                    "account_id": tx.account_id,
                    "contra_account_type": None,
                    "direction": "credit",
                    "amount": amount,
                },
            ]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported transaction_type '{tx.transaction_type}' for journal posting.",
        )

    @staticmethod
    def post_for_transaction(
        db: Session,
        tx: Transaction,
        *,
        currency: str = "INR",
    ) -> JournalEntry:
        """Post a balanced JournalEntry backed by a Transaction record."""
        desc = tx.description or tx.merchant or f"{tx.transaction_type.title()} transaction"
        lines_spec = JournalService.build_lines_for_transaction(tx)
        return JournalService.post_entry(
            db,
            user_id=tx.user_id,
            entry_date=tx.transaction_date,
            description=desc,
            lines_spec=lines_spec,
            transaction_id=tx.id,
            reference=tx.reference,
            currency=currency,
        )

    @staticmethod
    def reverse_entry(
        db: Session,
        *,
        user_id: uuid.UUID,
        entry_id: uuid.UUID,
        reason: Optional[str] = None,
    ) -> JournalEntry:
        """Create an immutable reversing JournalEntry for a posted entry."""
        orig = (
            db.query(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .filter(JournalEntry.id == entry_id, JournalEntry.user_id == user_id)
            .with_for_update()
            .first()
        )
        if not orig:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Journal entry not found.",
            )
        if orig.status == "reversed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Journal entry has already been reversed.",
            )

        reversed_lines = [
            {
                "account_id": line.account_id,
                "contra_account_type": line.contra_account_type,
                "direction": "credit" if line.direction == "debit" else "debit",
                "amount": line.amount,
            }
            for line in orig.lines
        ]

        orig.status = "reversed"
        reversal_desc = reason or f"Reversal of {orig.id}: {orig.description}"
        return JournalService.post_entry(
            db,
            user_id=user_id,
            entry_date=datetime.now(timezone.utc),
            description=reversal_desc,
            lines_spec=reversed_lines,
            transaction_id=None,
            reference=orig.reference,
            currency=orig.currency,
            reverses_entry_id=orig.id,
        )

    @staticmethod
    def reverse_for_transaction(
        db: Session,
        *,
        user_id: uuid.UUID,
        transaction_id: uuid.UUID,
        reason: Optional[str] = None,
    ) -> Optional[JournalEntry]:
        """Reverse the active posted JournalEntry associated with a Transaction, if any."""
        active_entry = (
            db.query(JournalEntry)
            .filter(
                JournalEntry.user_id == user_id,
                JournalEntry.transaction_id == transaction_id,
                JournalEntry.status == "posted",
            )
            .with_for_update()
            .first()
        )
        if not active_entry:
            return None
        return JournalService.reverse_entry(
            db,
            user_id=user_id,
            entry_id=active_entry.id,
            reason=reason,
        )

    @staticmethod
    def list_entries(
        db: Session,
        *,
        user_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> List[JournalEntry]:
        stmt = (
            select(JournalEntry)
            .options(selectinload(JournalEntry.lines))
            .where(JournalEntry.user_id == user_id)
            .order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
            .offset(offset)
            .limit(min(max(limit, 1), 100))
        )
        return list(db.scalars(stmt).all())

    @staticmethod
    def reconcile_account_balance(db: Session, *, account) -> Decimal:
        """
        Compute account balance from opening balance + immutable JournalLine postings.
        Asset accounts: opening + SUM(signed_amount)
        Credit card (liability) accounts: opening - SUM(signed_amount)
        """
        signed_sum = (
            db.query(func.coalesce(func.sum(JournalLine.signed_amount), Decimal("0.00")))
            .filter(JournalLine.account_id == account.id)
            .scalar()
        ) or Decimal("0.00")
        signed_sum = _quantize_money(signed_sum)
        if account.account_type == "credit_card":
            return _quantize_money(account.balance - signed_sum)
        return _quantize_money(account.balance + signed_sum)

    @staticmethod
    def get_trial_balance(db: Session, *, user_id: uuid.UUID) -> dict:
        row = (
            db.query(
                func.coalesce(
                    func.sum(case((JournalLine.direction == "debit", JournalLine.amount), else_=Decimal("0.00"))),
                    Decimal("0.00"),
                ).label("total_debits"),
                func.coalesce(
                    func.sum(case((JournalLine.direction == "credit", JournalLine.amount), else_=Decimal("0.00"))),
                    Decimal("0.00"),
                ).label("total_credits"),
                func.coalesce(func.sum(JournalLine.signed_amount), Decimal("0.00")).label("net_balance"),
                func.count(func.distinct(JournalEntry.id)).label("entry_count"),
            )
            .select_from(JournalLine)
            .join(JournalEntry, JournalEntry.id == JournalLine.entry_id)
            .filter(JournalEntry.user_id == user_id)
            .first()
        )
        total_debits = _quantize_money(row[0] if row else Decimal("0.00"))
        total_credits = _quantize_money(row[1] if row else Decimal("0.00"))
        net_balance = _quantize_money(row[2] if row else Decimal("0.00"))
        entry_count = int(row[3] if row else 0)
        return {
            "user_id": user_id,
            "total_debits": total_debits,
            "total_credits": total_credits,
            "net_balance": net_balance,
            "is_balanced": net_balance == Decimal("0.00") and total_debits == total_credits,
            "entry_count": entry_count,
        }
