"""Add DB CHECK constraints and refresh_session indexes

Revision ID: 019_db_integrity
Revises: 018_double_entry_journal
Create Date: 2026-12-28 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "019_db_integrity"
down_revision: Union[str, Sequence[str], None] = "018_double_entry_journal"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.create_check_constraint("ck_transactions_amount_positive", "amount > 0")
        batch_op.create_check_constraint(
            "ck_transactions_type",
            "transaction_type IN ('income', 'expense', 'transfer')",
        )
        batch_op.create_check_constraint(
            "ck_transactions_transfer_destination",
            "transaction_type <> 'transfer' OR (destination_account_id IS NOT NULL AND destination_account_id <> account_id)",
        )

    with op.batch_alter_table("accounts") as batch_op:
        batch_op.create_check_constraint(
            "ck_accounts_type",
            "account_type IN ('savings', 'current', 'checking', 'cash', 'investment', 'credit_card', 'other')",
        )
        batch_op.create_check_constraint(
            "ck_accounts_credit_limit_non_negative",
            "credit_limit IS NULL OR credit_limit >= 0",
        )
        batch_op.create_check_constraint(
            "ck_accounts_credit_limit_card_only",
            "credit_limit IS NULL OR account_type = 'credit_card'",
        )

    with op.batch_alter_table("users") as batch_op:
        batch_op.create_check_constraint(
            "ck_users_status",
            "status IN ('active', 'pending_deletion', 'suspended')",
        )

    op.create_index("ix_refresh_sessions_expires_at", "refresh_sessions", ["expires_at"], unique=False)
    op.drop_index("ix_refresh_sessions_token_hash", table_name="refresh_sessions")
    op.create_index("ix_refresh_sessions_token_hash", "refresh_sessions", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_refresh_sessions_token_hash", table_name="refresh_sessions")
    op.create_index("ix_refresh_sessions_token_hash", "refresh_sessions", ["token_hash"], unique=False)
    op.drop_index("ix_refresh_sessions_expires_at", table_name="refresh_sessions")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("ck_users_status", type_="check")

    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_constraint("ck_accounts_credit_limit_card_only", type_="check")
        batch_op.drop_constraint("ck_accounts_credit_limit_non_negative", type_="check")
        batch_op.drop_constraint("ck_accounts_type", type_="check")

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.drop_constraint("ck_transactions_transfer_destination", type_="check")
        batch_op.drop_constraint("ck_transactions_type", type_="check")
        batch_op.drop_constraint("ck_transactions_amount_positive", type_="check")
