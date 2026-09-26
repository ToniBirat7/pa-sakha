"""User safety baseline (#34, ADR 0011): minor-signal restriction and crisis counts.

`crisis_activations_daily` holds aggregate counts only (day, surface, layer), no user and no
content, so it needs no row-level security.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.add_column("users", sa.Column("restricted_at", sa.DateTime(timezone=True)))
    op.execute(f"GRANT UPDATE (restricted_at) ON users TO {APP_ROLE}")
    op.create_table(
        "crisis_activations_daily",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("surface", sa.Text(), primary_key=True),
        sa.Column("layer", sa.Text(), primary_key=True),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(f"GRANT SELECT, INSERT ON crisis_activations_daily TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (count) ON crisis_activations_daily TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("crisis_activations_daily")
    op.execute(f"REVOKE UPDATE (restricted_at) ON users FROM {APP_ROLE}")
    op.drop_column("users", "restricted_at")
