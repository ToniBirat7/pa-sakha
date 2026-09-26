"""Conversation messages (#86): one thread per user, text sealed under the user's key.

`disclosed` and `crisis` are plain flags so the AI-disclosure cadence and crisis counts need
no decryption. Row-level security is enabled and forced (ADR 0017).

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("disclosed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("crisis", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="role"),
    )
    op.create_index("ix_messages_user_id_created_at", "messages", ["user_id", "created_at"])
    op.execute("ALTER TABLE messages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE messages FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY messages_owner ON messages USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON messages TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("messages")
