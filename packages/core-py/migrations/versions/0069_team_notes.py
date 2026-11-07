"""Notes a person sends the team from Settings (ADR 0039), sealed with their key; the
reporting role sees only when each was sent and read.

Revision ID: 0069
Revises: 0068
"""

import sqlalchemy as sa
from alembic import op

revision = "0069"
down_revision = "0068"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"
REPORTING = "pa_sakha_reporting"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "team_notes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_team_notes_user_id", "team_notes", ["user_id"])
    op.execute("ALTER TABLE team_notes ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE team_notes FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY team_notes_owner ON team_notes USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT ON team_notes TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (read_at) ON team_notes TO {APP_ROLE}")
    op.execute(f"GRANT SELECT (user_id, id, content) ON team_notes TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (content) ON team_notes TO {ROTATOR}")
    op.execute(f"GRANT SELECT (id, user_id, created_at, read_at) ON team_notes TO {REPORTING}")
    op.execute(
        f"CREATE POLICY team_notes_reporting ON team_notes FOR SELECT TO {REPORTING} USING (true)"
    )
    # `beta feedback` also lists reported replies by id, for a recorded read (debug read-report).
    op.execute(f"GRANT SELECT (id, created_at) ON reply_reports TO {REPORTING}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT (id, created_at) ON reply_reports FROM {REPORTING}")
    op.drop_table("team_notes")
