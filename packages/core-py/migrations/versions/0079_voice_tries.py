"""The clips heard and sentences said for each person, counted for an hour (hardening backlog
N41): the beta refuses no spend, so a token that leaked could otherwise spend the free keys
every tester shares. A new table: the code before this migration never reads it.

Revision ID: 0079
Revises: 0078
"""

import sqlalchemy as sa
from alembic import op

revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "voice_tries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "tried_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('hear', 'say')", name="ck_voice_tries_kind"),
    )
    op.create_index(
        "ix_voice_tries_user_id_kind_tried_at", "voice_tries", ["user_id", "kind", "tried_at"]
    )
    op.execute("ALTER TABLE voice_tries ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE voice_tries FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY voice_tries_owner ON voice_tries "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON voice_tries TO pa_sakha_app")


def downgrade() -> None:
    op.drop_table("voice_tries")
