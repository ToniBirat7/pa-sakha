"""Questions a ritual raises (C1, #121; report 18 section 7.6).

The evening "Did I get these right?" comes with a card of the same facts, answered with a tap
and acted on by code. A-39 holds questions to three waiting at once outside chat and the
rituals, so a card a ritual raised is marked here, in the clear, and left out of that count.
Which facts it asks about is sealed with its wording.

Revision ID: 0044
Revises: 0043
"""

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "questions",
        sa.Column("ritual", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("questions", "ritual")
