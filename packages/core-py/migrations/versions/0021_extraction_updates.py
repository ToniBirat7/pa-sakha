"""Dumps that update the list (#28, ADR 0024): how many open items a dump closed or moved.

Extraction now sees the user's open tasks and promises, so "sent didi the template, done" marks
one done and "the deadline is the 4th, not the 5th" moves one, instead of adding a second item.
Counts only, like the other columns.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    for column in ("completed", "moved"):
        op.add_column(
            "extractions", sa.Column(column, sa.Integer(), server_default="0", nullable=False)
        )
    # A replay overwrites a held or failed record's counts (0008).
    op.execute(f"GRANT UPDATE (completed, moved) ON extractions TO {APP_ROLE}")


def downgrade() -> None:
    for column in ("completed", "moved"):
        op.drop_column("extractions", column)
