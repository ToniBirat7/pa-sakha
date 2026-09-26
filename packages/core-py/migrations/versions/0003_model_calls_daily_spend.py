"""Model-call ledger and per-user daily spend for budgets and cost analytics (#16, ADR 0004).

No content is stored here, only tier, endpoint, tokens and cost, so nothing needs sealing.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "model_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(12, 8), nullable=False),
        sa.Column("registry_version", sa.Integer(), nullable=False),
        sa.Column("fallback", sa.Boolean(), nullable=False),
        sa.Column("zdr", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_model_calls_user_id_at", "model_calls", ["user_id", "at"])
    op.create_table(
        "user_daily_spend",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("cost_usd", sa.Numeric(12, 8), nullable=False, server_default="0"),
    )
    grants = {
        "model_calls": "SELECT, INSERT, DELETE",
        "user_daily_spend": "SELECT, INSERT, DELETE",
    }
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (cost_usd) ON user_daily_spend TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("user_daily_spend")
    op.drop_table("model_calls")
