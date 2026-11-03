"""Voice timings (report 43, step 1): how long each stage of a spoken turn took on the device.

A phone or a browser sends, after each spoken turn, four durations measured on its own clock
from the end of speech: until the words came back, until the first of the reply was written,
until its first sound, and the whole. No user, no content, no device id: only the platform and
the numbers, which `ops voice` reads as p50 and p95 per stage. Kept 30 days, as attempts are.

Revision ID: 0058
Revises: 0057
"""

import sqlalchemy as sa
from alembic import op

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
REPORTING = "pa_sakha_reporting"


def upgrade() -> None:
    op.create_table(
        "voice_timings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("heard_ms", sa.Integer(), nullable=True),
        sa.Column("written_ms", sa.Integer(), nullable=True),
        sa.Column("sounded_ms", sa.Integer(), nullable=True),
        sa.Column("total_ms", sa.Integer(), nullable=True),
        sa.CheckConstraint("platform IN ('android', 'web')", name="ck_voice_timings_platform"),
    )
    op.create_index("ix_voice_timings_at", "voice_timings", ["at"])
    op.execute(f"GRANT SELECT, INSERT, DELETE ON voice_timings TO {APP_ROLE}")
    op.execute(f"GRANT SELECT ON voice_timings TO {REPORTING}")


def downgrade() -> None:
    op.drop_table("voice_timings")
