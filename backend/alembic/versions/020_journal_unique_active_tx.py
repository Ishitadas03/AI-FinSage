"""Add unique partial index preventing duplicate active journal entries per transaction

Revision ID: 020_journal_unique_active_tx
Revises: 019_db_integrity
Create Date: 2026-12-28 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "020_journal_unique_active_tx"
down_revision: Union[str, Sequence[str], None] = "019_db_integrity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "uq_journal_entries_active_transaction",
        "journal_entries",
        ["transaction_id"],
        unique=True,
        postgresql_where=sa.text("transaction_id IS NOT NULL AND status = 'posted'"),
        sqlite_where=sa.text("transaction_id IS NOT NULL AND status = 'posted'"),
    )


def downgrade() -> None:
    op.drop_index("uq_journal_entries_active_transaction", table_name="journal_entries")
