"""A process may say it is no longer answering a message it took.

`taken_by` (migration 0048) names the process that took a message, and another process reads
a live taker as still answering. A turn that failed in a process which lives on left the
message so: sent again to another process, it waited for the sweep (report 28 section 12.6).
The app may now change that one column, to mark the message as left. The rest of a message
stays as written: no other column is granted.

Revision ID: 0050
Revises: 0049
"""

from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.execute(f"GRANT UPDATE (taken_by) ON messages TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE UPDATE (taken_by) ON messages FROM {APP_ROLE}")
