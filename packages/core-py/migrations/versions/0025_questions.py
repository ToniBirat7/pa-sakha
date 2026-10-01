"""Questions (#117, ADR 0028): what Sakha asks the person instead of guessing.

A question is a row of its own, not a line in a reply: it keeps the answers offered, stays
open until the person answers or skips it or it expires, and is answered once. The wording,
the answers offered and the answer given are sealed; the status, whether the turn had read
someone else's words (`tainted`) and the times are in the clear. Row-level security is
enabled and forced.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("tainted", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("status IN ('open', 'answered', 'skipped', 'expired')", name="status"),
    )
    op.create_index("ix_questions_user_id_status", "questions", ["user_id", "status"])
    op.execute("ALTER TABLE questions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE questions FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY questions_owner ON questions USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON questions TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (status, answered_at, content) ON questions TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("questions")
