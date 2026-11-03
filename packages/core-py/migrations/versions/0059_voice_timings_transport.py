"""Which way a timed spoken turn went: the clip routes, or the live socket (report 43 step 2).

The socket stays off by default until its stages are compared with the clip's, so each row says
which it was. Rows from before this say `clip`, the only way there was.

Revision ID: 0059
Revises: 0058
"""

import sqlalchemy as sa
from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "voice_timings",
        sa.Column("transport", sa.Text(), server_default="clip", nullable=False),
    )
    op.create_check_constraint(
        "ck_voice_timings_transport", "voice_timings", "transport IN ('clip', 'socket')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_voice_timings_transport", "voice_timings", type_="check")
    op.drop_column("voice_timings", "transport")
