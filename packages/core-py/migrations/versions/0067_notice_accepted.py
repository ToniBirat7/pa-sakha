"""The notice of who reads what, accepted with the 18+ confirmation (ADR 0039).

Nepal's Privacy Act 2075 s.23: personal data is collected only with consent, after the person
is told what is collected, why and by whom. Accounts that exist are not marked as having
accepted: their people are asked at their next start.

Revision ID: 0067
Revises: 0066
"""

import sqlalchemy as sa
from alembic import op

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.add_column("users", sa.Column("notice_version", sa.SmallInteger()))
    op.add_column("users", sa.Column("notice_accepted_at", sa.DateTime(timezone=True)))
    op.execute(f"GRANT UPDATE (notice_version, notice_accepted_at) ON users TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_column("users", "notice_accepted_at")
    op.drop_column("users", "notice_version")
