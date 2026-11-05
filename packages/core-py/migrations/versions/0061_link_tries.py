"""Links a person tried to keep, counted in Postgres so every API task counts them (B3).

Revision ID: 0061
Revises: 0060
"""

import sqlalchemy as sa
from alembic import op

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "link_tries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "tried_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_link_tries_user_id_tried_at", "link_tries", ["user_id", "tried_at"])
    op.execute("ALTER TABLE link_tries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE link_tries FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY link_tries_owner ON link_tries "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON link_tries TO pa_sakha_app")


def downgrade() -> None:
    op.drop_table("link_tries")
