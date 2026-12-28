import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import CheckConstraint, String, DateTime, Numeric, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    account_type: Mapped[str] = mapped_column(
        String(50),
        index=True,
        nullable=False,
    )
    balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        default=Decimal("0.00"),
        server_default="0.00",
        nullable=False,
    )
    credit_limit: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2),
        default=None,
        nullable=True,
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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    user = relationship("User", backref="accounts")

    __table_args__ = (
        CheckConstraint(
            "account_type IN ('savings', 'current', 'checking', 'cash', 'investment', 'credit_card', 'other')",
            name="ck_accounts_type",
        ),
        CheckConstraint(
            "credit_limit IS NULL OR credit_limit >= 0",
            name="ck_accounts_credit_limit_non_negative",
        ),
        CheckConstraint(
            "credit_limit IS NULL OR account_type = 'credit_card'",
            name="ck_accounts_credit_limit_card_only",
        ),
    )

    def __repr__(self) -> str:
        return f"<Account id={self.id} user_id={self.user_id} name={self.name} balance={self.balance} credit_limit={self.credit_limit} currency={self.currency}>"

