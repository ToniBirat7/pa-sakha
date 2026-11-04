"""What a person said in Talk that is still to be read into memory.

Talk reads a person's words a stretch at a time (`chat.keep_spoken`); until a stretch is read,
its messages carry `to_read`, so a process that dies mid-session loses none of it for memory
and the next Talk reads what was left. The app may clear the flag, and no other column of a
message is granted to it beyond those before (as 0050 and 0062 did). The partial index holds
only the few waiting rows; `messages` already has rows, so it is built concurrently.

Revision ID: 0063
Revises: 0062
"""

import sqlalchemy as sa
from alembic import op

revision = "0063"
down_revision = "0062"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("to_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.execute(f"GRANT UPDATE (to_read) ON messages TO {APP_ROLE}")
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_to_read "
            "ON messages (user_id) WHERE to_read"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_to_read")
    op.execute(f"REVOKE UPDATE (to_read) ON messages FROM {APP_ROLE}")
    op.drop_column("messages", "to_read")
