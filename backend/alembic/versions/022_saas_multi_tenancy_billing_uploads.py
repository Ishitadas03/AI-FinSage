"""Add multi-tenancy (organizations, memberships, RLS), subscriptions, usage_meters, and statement_uploads

Revision ID: 022_saas_multi_tenancy
Revises: 021_journal_retention
Create Date: 2026-12-28 19:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "022_saas_multi_tenancy"
down_revision: Union[str, Sequence[str], None] = "021_journal_retention"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_SCOPED_TABLES = [
    "accounts",
    "transactions",
    "loans",
    "financial_goals",
    "financial_budgets",
    "recurring_bills",
    "notifications",
    "chat_messages",
]


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("is_personal", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
        sa.UniqueConstraint("stripe_customer_id"),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.create_table(
        "memberships",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=32), server_default="owner", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'admin', 'member', 'viewer')", name="ck_memberships_role"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_memberships_user_org"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"], unique=False)
    op.create_index("ix_memberships_organization_id", "memberships", ["organization_id"], unique=False)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("plan", sa.String(length=32), server_default="free", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("stripe_customer_id", sa.String(length=255), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(length=255), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("plan IN ('free', 'pro', 'business')", name="ck_subscriptions_plan"),
        sa.CheckConstraint(
            "status IN ('inactive', 'trialing', 'active', 'past_due', 'cancelled')",
            name="ck_subscriptions_status",
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
        sa.UniqueConstraint("stripe_customer_id"),
        sa.UniqueConstraint("stripe_subscription_id"),
    )
    op.create_index("ix_subscriptions_organization_id", "subscriptions", ["organization_id"], unique=True)

    op.create_table(
        "usage_meters",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("period_key", sa.String(length=7), nullable=False),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("count >= 0", name="ck_usage_meters_count_non_negative"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "metric", "period_key", name="uq_usage_meters_org_metric_period"),
    )
    op.create_index("ix_usage_meters_organization_id", "usage_meters", ["organization_id"], unique=False)

    op.create_table(
        "statement_uploads",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=True),
        sa.Column("account_id", sa.UUID(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("duplicate_policy", sa.String(length=32), nullable=False),
        sa.Column("raw_content", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("total_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("imported_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_statement_uploads_status",
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_statement_uploads_user_id", "statement_uploads", ["user_id"], unique=False)
    op.create_index("ix_statement_uploads_organization_id", "statement_uploads", ["organization_id"], unique=False)
    op.create_index("ix_statement_uploads_account_id", "statement_uploads", ["account_id"], unique=False)
    op.create_index("ix_statement_uploads_status", "statement_uploads", ["status"], unique=False)

    bind = op.get_bind()
    for tbl in TENANT_SCOPED_TABLES:
        with op.batch_alter_table(tbl) as batch_op:
            batch_op.add_column(sa.Column("organization_id", sa.UUID(), nullable=True))
            if bind.dialect.name == "postgresql":
                batch_op.create_foreign_key(
                    f"fk_{tbl}_organization_id_organizations",
                    "organizations",
                    ["organization_id"],
                    ["id"],
                    ondelete="CASCADE",
                )
        op.create_index(f"ix_{tbl}_organization_id", tbl, ["organization_id"], unique=False)

        if bind.dialect.name == "postgresql":
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY {tbl}_tenant_isolation ON {tbl}
                USING (
                    NULLIF(current_setting('app.current_tenant_id', true), '') IS NULL
                    OR organization_id::text = current_setting('app.current_tenant_id', true)
                )
                WITH CHECK (
                    NULLIF(current_setting('app.current_tenant_id', true), '') IS NULL
                    OR organization_id::text = current_setting('app.current_tenant_id', true)
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    for tbl in reversed(TENANT_SCOPED_TABLES):
        if bind.dialect.name == "postgresql":
            op.execute(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl};")
            op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")
        op.drop_index(f"ix_{tbl}_organization_id", table_name=tbl)
        with op.batch_alter_table(tbl) as batch_op:
            if bind.dialect.name == "postgresql":
                batch_op.drop_constraint(f"fk_{tbl}_organization_id_organizations", type_="foreignkey")
            batch_op.drop_column("organization_id")

    op.drop_index("ix_statement_uploads_status", table_name="statement_uploads")
    op.drop_index("ix_statement_uploads_account_id", table_name="statement_uploads")
    op.drop_index("ix_statement_uploads_organization_id", table_name="statement_uploads")
    op.drop_index("ix_statement_uploads_user_id", table_name="statement_uploads")
    op.drop_table("statement_uploads")

    op.drop_index("ix_usage_meters_organization_id", table_name="usage_meters")
    op.drop_table("usage_meters")

    op.drop_index("ix_subscriptions_organization_id", table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_index("ix_memberships_organization_id", table_name="memberships")
    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_table("memberships")

    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_table("organizations")
