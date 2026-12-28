"""Preserve immutable journal & audit history across user account deletion

Revision ID: 021_journal_retention
Revises: 020_journal_unique_active_tx
Create Date: 2026-12-28 19:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "021_journal_retention"
down_revision: Union[str, Sequence[str], None] = "020_journal_unique_active_tx"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()

    with op.batch_alter_table("journal_entries") as batch_op:
        batch_op.add_column(sa.Column("retained_user_ref", sa.String(length=64), nullable=True))
        batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=True)
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("journal_entries_user_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "journal_entries_user_id_fkey",
                "users",
                ["user_id"],
                ["id"],
                ondelete="SET NULL",
            )
    op.create_index("ix_journal_entries_retained_user_ref", "journal_entries", ["retained_user_ref"], unique=False)

    with op.batch_alter_table("journal_lines") as batch_op:
        batch_op.add_column(sa.Column("retained_account_ref", sa.String(length=64), nullable=True))
        batch_op.drop_constraint("ck_journal_lines_account_or_contra", type_="check")
        batch_op.create_check_constraint(
            "ck_journal_lines_account_or_contra",
            "(account_id IS NOT NULL AND contra_account_type IS NULL AND retained_account_ref IS NULL) OR "
            "(account_id IS NULL AND retained_account_ref IS NOT NULL AND contra_account_type IS NULL) OR "
            "(account_id IS NULL AND retained_account_ref IS NULL AND contra_account_type IN ('income', 'expense', 'equity'))",
        )
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("journal_lines_account_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "journal_lines_account_id_fkey",
                "accounts",
                ["account_id"],
                ["id"],
                ondelete="SET NULL",
            )

    with op.batch_alter_table("audit_logs") as batch_op:
        batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=True)
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("audit_logs_user_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "audit_logs_user_id_fkey",
                "users",
                ["user_id"],
                ["id"],
                ondelete="SET NULL",
            )

    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_journal_entry_immutable()
            RETURNS TRIGGER AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'JournalEntry records are immutable and cannot be deleted; post a reversal instead';
                END IF;
                IF OLD.status = 'posted' AND NEW.status = 'reversed'
                   AND OLD.user_id IS NOT DISTINCT FROM NEW.user_id
                   AND OLD.entry_date = NEW.entry_date
                   AND OLD.description = NEW.description
                   AND OLD.currency = NEW.currency THEN
                    RETURN NEW;
                END IF;
                IF OLD.user_id IS NOT NULL AND NEW.user_id IS NULL
                   AND NEW.retained_user_ref IS NOT NULL
                   AND OLD.entry_date = NEW.entry_date
                   AND OLD.description = NEW.description
                   AND OLD.status = NEW.status
                   AND OLD.currency = NEW.currency THEN
                    RETURN NEW;
                END IF;
                IF OLD.transaction_id IS NOT NULL AND NEW.transaction_id IS NULL
                   AND OLD.user_id IS NOT DISTINCT FROM NEW.user_id
                   AND OLD.retained_user_ref IS NOT DISTINCT FROM NEW.retained_user_ref
                   AND OLD.entry_date = NEW.entry_date
                   AND OLD.description = NEW.description
                   AND OLD.status = NEW.status
                   AND OLD.currency = NEW.currency THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'Posted JournalEntry records are immutable and cannot be modified';
            END;
            $$ LANGUAGE plpgsql;

            CREATE OR REPLACE FUNCTION fn_journal_line_immutable()
            RETURNS TRIGGER AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'JournalLine records are strictly immutable and cannot be modified or deleted';
                END IF;
                IF OLD.account_id IS NOT NULL AND NEW.account_id IS NULL
                   AND NEW.retained_account_ref IS NOT NULL
                   AND OLD.entry_id = NEW.entry_id
                   AND OLD.line_no = NEW.line_no
                   AND OLD.direction = NEW.direction
                   AND OLD.amount = NEW.amount
                   AND OLD.signed_amount = NEW.signed_amount THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'JournalLine records are strictly immutable and cannot be modified or deleted';
            END;
            $$ LANGUAGE plpgsql;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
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

            CREATE OR REPLACE FUNCTION fn_journal_line_immutable()
            RETURNS TRIGGER AS $$
            BEGIN
                RAISE EXCEPTION 'JournalLine records are strictly immutable and cannot be modified or deleted';
            END;
            $$ LANGUAGE plpgsql;
            """
        )

    with op.batch_alter_table("audit_logs") as batch_op:
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("audit_logs_user_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "audit_logs_user_id_fkey",
                "users",
                ["user_id"],
                ["id"],
                ondelete="CASCADE",
            )
        batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=False)

    with op.batch_alter_table("journal_lines") as batch_op:
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("journal_lines_account_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "journal_lines_account_id_fkey",
                "accounts",
                ["account_id"],
                ["id"],
                ondelete="CASCADE",
            )
        batch_op.drop_constraint("ck_journal_lines_account_or_contra", type_="check")
        batch_op.create_check_constraint(
            "ck_journal_lines_account_or_contra",
            "(account_id IS NOT NULL AND contra_account_type IS NULL) OR "
            "(account_id IS NULL AND contra_account_type IN ('income', 'expense', 'equity'))",
        )
        batch_op.drop_column("retained_account_ref")

    op.drop_index("ix_journal_entries_retained_user_ref", table_name="journal_entries")
    with op.batch_alter_table("journal_entries") as batch_op:
        if bind.dialect.name == "postgresql":
            batch_op.drop_constraint("journal_entries_user_id_fkey", type_="foreignkey")
            batch_op.create_foreign_key(
                "journal_entries_user_id_fkey",
                "users",
                ["user_id"],
                ["id"],
                ondelete="CASCADE",
            )
        batch_op.alter_column("user_id", existing_type=sa.UUID(), nullable=False)
        batch_op.drop_column("retained_user_ref")
