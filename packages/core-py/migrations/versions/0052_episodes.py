"""Episodes (ADR 0034, A-72): what happened on a day and what the person said they felt.

An episode is the person's own words from one capture, with the day it happened. The quote,
the names of people and places and the feeling are sealed; the day is in the clear, like an
item's date, so a month can be read without opening every row. It belongs to its capture:
deleting the capture deletes it, so `rights.delete_event` and its replay after a restore
need no branch of their own. It is written by the sort that runs after a capture, never by
a chat turn's tools, so it carries the capture's id and no `turn_id`. Row-level security is
enabled and forced, and the rotator may read and reseal its content.

Revision ID: 0052
Revises: 0051
"""

import sqlalchemy as sa
from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "episodes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "source_event_id",
            sa.Uuid(),
            sa.ForeignKey("events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_episodes_user_id_day", "episodes", ["user_id", "day"])
    op.create_index("ix_episodes_source_event_id", "episodes", ["source_event_id"])
    op.execute("ALTER TABLE episodes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE episodes FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY episodes_owner ON episodes USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON episodes TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (day, content) ON episodes TO {APP_ROLE}")
    op.execute(f"GRANT SELECT (user_id, id, content) ON episodes TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (content) ON episodes TO {ROTATOR}")
    op.add_column(
        "extractions",
        sa.Column("episodes", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(f"GRANT UPDATE (episodes) ON extractions TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_column("extractions", "episodes")
    op.drop_table("episodes")
