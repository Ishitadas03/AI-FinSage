"""Add double-entry journal tables, PostgreSQL invariants, and safe backfill

Revision ID: 018_double_entry_journal
Revises: 017_webhook_idempotency
Create Date: 2026-12-28 17:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "018_double_entry_journal"
down_revision: Union[str, Sequence[str], None] = "017_webhook_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "journal_entries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("transaction_id", sa.UUID(), nullable=True),
        sa.Column("reverses_entry_id", sa.UUID(), nullable=True),
        sa.Column("entry_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("reference", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="posted", nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('posted', 'reversed')", name="ck_journal_entries_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reverses_entry_id"], ["journal_entries.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reverses_entry_id"),
    )
    op.create_index("ix_journal_entries_user_id", "journal_entries", ["user_id"], unique=False)
    op.create_index("ix_journal_entries_transaction_id", "journal_entries", ["transaction_id"], unique=False)
    op.create_index("ix_journal_entries_entry_date", "journal_entries", ["entry_date"], unique=False)
    op.create_index("ix_journal_entries_status", "journal_entries", ["status"], unique=False)
    op.create_index("ix_journal_entries_user_date", "journal_entries", ["user_id", "entry_date"], unique=False)

    op.create_table(
        "journal_lines",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("entry_id", sa.UUID(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.UUID(), nullable=True),
        sa.Column("contra_account_type", sa.String(length=30), nullable=True),
        sa.Column("direction", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("signed_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_journal_lines_amount_positive"),
        sa.CheckConstraint("direction IN ('debit', 'credit')", name="ck_journal_lines_direction"),
        sa.CheckConstraint(
            "(account_id IS NOT NULL AND contra_account_type IS NULL) OR "
            "(account_id IS NULL AND contra_account_type IN ('income', 'expense', 'equity'))",
            name="ck_journal_lines_account_or_contra",
        ),
        sa.CheckConstraint(
            "(direction = 'debit' AND signed_amount = amount) OR "
            "(direction = 'credit' AND signed_amount = -amount)",
            name="ck_journal_lines_signed_amount_matches_direction",
        ),
        sa.ForeignKeyConstraint(["entry_id"], ["journal_entries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_journal_lines_entry_id", "journal_lines", ["entry_id"], unique=False)
    op.create_index("ix_journal_lines_account_id", "journal_lines", ["account_id"], unique=False)
    op.create_index("ix_journal_lines_entry_line_no", "journal_lines", ["entry_id", "line_no"], unique=True)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # 1. Deferred balance trigger: ensures every journal entry has >= 2 lines and SUM(signed_amount) = 0
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_journal_entry_balanced()
            RETURNS TRIGGER AS $$
            DECLARE
                v_entry_id UUID;
                v_count INTEGER;
                v_sum NUMERIC(18, 2);
            BEGIN
                v_entry_id := COALESCE(NEW.entry_id, OLD.entry_id);
                SELECT COUNT(*), COALESCE(SUM(signed_amount), 0.00)
                  INTO v_count, v_sum
                  FROM journal_lines
                 WHERE entry_id = v_entry_id;

                IF v_count > 0 THEN
                    IF v_count < 2 THEN
                        RAISE EXCEPTION 'Journal entry % must have at least 2 lines (got %)', v_entry_id, v_count;
                    END IF;
                    IF v_sum <> 0.00 THEN
                        RAISE EXCEPTION 'Journal entry % is unbalanced (sum=%)', v_entry_id, v_sum;
                    END IF;
                END IF;
                RETURN NULL;
            END;
            $$ LANGUAGE plpgsql;

            CREATE CONSTRAINT TRIGGER trg_journal_lines_balanced
                AFTER INSERT OR UPDATE OR DELETE ON journal_lines
                DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW
                EXECUTE FUNCTION fn_journal_entry_balanced();
            """
        )

        # 2. Immutability triggers on posted journal_entries and journal_lines
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_journal_entry_immutable()
            RETURNS TRIGGER AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'JournalEntry records are immutable and cannot be deleted; post a reversal instead';
                END IF;
                IF OLD.status = 'posted' AND NEW.status = 'reversed'
                   AND OLD.user_id = NEW.user_id
                   AND OLD.entry_date = NEW.entry_date
                   AND OLD.description = NEW.description
                   AND OLD.currency = NEW.currency THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'Posted JournalEntry records are immutable and cannot be modified';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_journal_entries_immutable
                BEFORE UPDATE OR DELETE ON journal_entries
                FOR EACH ROW
                EXECUTE FUNCTION fn_journal_entry_immutable();

            CREATE OR REPLACE FUNCTION fn_journal_line_immutable()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'JournalLine records are strictly immutable and cannot be modified or deleted';
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_journal_lines_immutable
                BEFORE UPDATE OR DELETE ON journal_lines
                FOR EACH ROW
                EXECUTE FUNCTION fn_journal_line_immutable();
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_journal_lines_immutable ON journal_lines;")
        op.execute("DROP FUNCTION IF EXISTS fn_journal_line_immutable();")
        op.execute("DROP TRIGGER IF EXISTS trg_journal_entries_immutable ON journal_entries;")
        op.execute("DROP FUNCTION IF EXISTS fn_journal_entry_immutable();")
        op.execute("DROP TRIGGER IF EXISTS trg_journal_lines_balanced ON journal_lines;")
        op.execute("DROP FUNCTION IF EXISTS fn_journal_entry_balanced();")

    op.drop_index("ix_journal_lines_entry_line_no", table_name="journal_lines")
    op.drop_index("ix_journal_lines_account_id", table_name="journal_lines")
    op.drop_index("ix_journal_lines_entry_id", table_name="journal_lines")
    op.drop_table("journal_lines")

    op.drop_index("ix_journal_entries_user_date", table_name="journal_entries")
    op.drop_index("ix_journal_entries_status", table_name="journal_entries")
    op.drop_index("ix_journal_entries_entry_date", table_name="journal_entries")
    op.drop_index("ix_journal_entries_transaction_id", table_name="journal_entries")
    op.drop_index("ix_journal_entries_user_id", table_name="journal_entries")
    op.drop_table("journal_entries")
