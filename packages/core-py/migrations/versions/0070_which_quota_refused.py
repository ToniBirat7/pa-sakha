"""A provider attempt refused with 429 keeps the quota the answer named (Gemini's quotaId,
such as GenerateRequestsPerDayPerProjectPerModel-FreeTier): names only, never content, so
`ops health` tells a spent day from a busy minute (the founder's live test of 2026-11-07
showed only the status; report 56 section 6).

Revision ID: 0070
Revises: 0069
"""

import sqlalchemy as sa
from alembic import op

revision = "0070"
down_revision = "0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("provider_attempts", sa.Column("quota", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("provider_attempts", "quota")
