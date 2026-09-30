"""Provider attempts and per-user daily tokens (ADR 0004, 0020): capacity is guarded and seen.

The model-call ledger records billed answers per user. This records each attempt, answered or
not, with no user and no content: which endpoint, which key slot (its position in the list,
never the key), the HTTP status, latency and tokens. It shows rate limits, outages and how
close each key is to its provider's daily cap before users notice. Kept 30 days.

Free models cost nothing, so a spend cap never stops one person from using a shared daily
token cap for everyone; `user_daily_spend.tokens` lets the runtime cap tokens per user too.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
REPORTING = "pa_sakha_reporting"


def upgrade() -> None:
    op.create_table(
        "provider_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("slot", sa.SmallInteger(), nullable=False),
        sa.Column("status", sa.SmallInteger(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("output_tokens", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index("ix_provider_attempts_at", "provider_attempts", ["at"])
    op.execute(f"GRANT SELECT, INSERT, DELETE ON provider_attempts TO {APP_ROLE}")
    op.execute(f"GRANT SELECT ON provider_attempts TO {REPORTING}")
    op.add_column(
        "user_daily_spend",
        sa.Column("tokens", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.execute(f"GRANT UPDATE (tokens) ON user_daily_spend TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_column("user_daily_spend", "tokens")
    op.drop_table("provider_attempts")
