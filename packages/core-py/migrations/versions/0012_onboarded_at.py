"""Onboarding (#27): when the user finished the onboarding interview.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_settings", sa.Column("onboarded_at", sa.DateTime(timezone=True)))
    op.execute("GRANT UPDATE (onboarded_at) ON user_settings TO pa_sakha_app")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (onboarded_at) ON user_settings FROM pa_sakha_app")
    op.drop_column("user_settings", "onboarded_at")
