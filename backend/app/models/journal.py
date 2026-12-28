"""
Double-Entry Accounting Journal Models (Phase B1).

Implements immutable JournalEntry and JournalLine records enforcing the
fundamental accounting invariant: SUM(debits) == SUM(credits) (SUM(signed_amount) == 0).
Posted entries and lines cannot be mutated or deleted; corrections are recorded
exclusively via reversing entries (reverses_entry_id).
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    event,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    retained_user_ref: Mapped[Optional[str]] = mapped_column(
        String(64),
        index=True,
        nullable=True,
    )
    transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    reverses_entry_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="RESTRICT"),
        unique=True,
        nullable=True,
    )
    entry_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    description: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    reference: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="posted",
        server_default="posted",
        index=True,
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        default="INR",
        server_default="INR",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    lines = relationship(
        "JournalLine",
        back_populates="entry",
        cascade="all, delete-orphan",
        order_by="JournalLine.line_no",
    )

    __table_args__ = (
        CheckConstraint("status IN ('posted', 'reversed')", name="ck_journal_entries_status"),
        Index("ix_journal_entries_user_date", "user_id", "entry_date"),
        Index(
            "uq_journal_entries_active_transaction",
            "transaction_id",
            unique=True,
            postgresql_where=text("transaction_id IS NOT NULL AND status = 'posted'"),
            sqlite_where=text("transaction_id IS NOT NULL AND status = 'posted'"),
        ),
    )

    def __repr__(self) -> str:
        return f"<JournalEntry id={self.id} user_id={self.user_id} status={self.status}>"


class JournalLine(Base):
    __tablename__ = "journal_lines"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )
    entry_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("journal_entries.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    line_no: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    account_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("accounts.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    retained_account_ref: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )
    contra_account_type: Mapped[Optional[str]] = mapped_column(
        String(30),
        nullable=True,
    )
    direction: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )
    signed_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    entry = relationship("JournalEntry", back_populates="lines")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_journal_lines_amount_positive"),
        CheckConstraint("direction IN ('debit', 'credit')", name="ck_journal_lines_direction"),
        CheckConstraint(
            "(account_id IS NOT NULL AND contra_account_type IS NULL AND retained_account_ref IS NULL) OR "
            "(account_id IS NULL AND retained_account_ref IS NOT NULL AND contra_account_type IS NULL) OR "
            "(account_id IS NULL AND retained_account_ref IS NULL AND contra_account_type IN ('income', 'expense', 'equity'))",
            name="ck_journal_lines_account_or_contra",
        ),
        CheckConstraint(
            "(direction = 'debit' AND signed_amount = amount) OR "
            "(direction = 'credit' AND signed_amount = -amount)",
            name="ck_journal_lines_signed_amount_matches_direction",
        ),
        Index("ix_journal_lines_entry_line_no", "entry_id", "line_no", unique=True),
    )

    def __repr__(self) -> str:
        return (
            f"<JournalLine id={self.id} entry_id={self.entry_id} "
            f"direction={self.direction} amount={self.amount}>"
        )


@event.listens_for(JournalEntry, "before_update")
def _prevent_journal_entry_mutation(mapper, connection, target):
    """Allow only posted -> reversed status transition or user_id anonymization on retention."""
    from sqlalchemy import inspect as sa_inspect

    state = sa_inspect(target)
    changed = {
        attr.key
        for attr in state.attrs
        if attr.history.has_changes()
    }
    if changed == {"status"}:
        hist = state.attrs.status.history
        if hist.deleted == ["posted"] and hist.added == ["reversed"]:
            return
    if changed.issubset({"user_id", "retained_user_ref"}) and target.user_id is None and target.retained_user_ref:
        return
    raise ValueError("Posted JournalEntry records are immutable and cannot be modified.")


@event.listens_for(JournalLine, "before_update")
def _prevent_journal_line_mutation(mapper, connection, target):
    """Allow only account_id anonymization on user deletion retention."""
    from sqlalchemy import inspect as sa_inspect

    state = sa_inspect(target)
    changed = {
        attr.key
        for attr in state.attrs
        if attr.history.has_changes()
    }
    if (
        changed.issubset({"account_id", "retained_account_ref"})
        and target.account_id is None
        and target.retained_account_ref
    ):
        return
    raise ValueError("JournalLine records are strictly immutable and cannot be modified.")


@event.listens_for(JournalEntry, "before_delete")
def _prevent_journal_entry_delete(mapper, connection, target):
    raise ValueError("JournalEntry records are immutable and cannot be deleted; post a reversal instead.")


@event.listens_for(JournalLine, "before_delete")
def _prevent_journal_line_delete(mapper, connection, target):
    raise ValueError("JournalLine records are strictly immutable and cannot be deleted.")
