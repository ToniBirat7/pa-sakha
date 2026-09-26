"""Telemetry subject per user and the usage_daily view (#17, ADR 0020).

Traces identify a user only by a random UUIDv4 (`telemetry_subject`), never by `users.id`, whose
UUIDv7 leaks the sign-up time. Deleting the user deletes the mapping, so leftover traces become
unlinkable. `usage_daily` is cost per user per day from the model-call ledger; it runs with the
caller's privileges, so row-level security still applies.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "telemetry_subject",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
    )
    op.create_unique_constraint("uq_users_telemetry_subject", "users", ["telemetry_subject"])
    op.execute(
        """
        CREATE VIEW usage_daily WITH (security_invoker = true) AS
        SELECT user_id,
               (at AT TIME ZONE 'UTC')::date AS day,
               tier,
               endpoint,
               count(*) AS calls,
               sum(input_tokens) AS input_tokens,
               sum(output_tokens) AS output_tokens,
               sum(cost_usd) AS cost_usd,
               bool_or(fallback) AS any_fallback
        FROM model_calls
        GROUP BY 1, 2, 3, 4
        """
    )
    op.execute(f"GRANT SELECT ON usage_daily TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP VIEW usage_daily")
    op.drop_constraint("uq_users_telemetry_subject", "users")
    op.drop_column("users", "telemetry_subject")
