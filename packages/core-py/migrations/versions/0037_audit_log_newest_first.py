"""An index for reading the newest audit rows of one person (report 29, G6).

The audit log was read whole and sorted on every view. It is now read newest first with a
limit, which this index answers without a sort.

Revision ID: 0037
Revises: 0036
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_audit_log_user_id_at", "audit_log", ["user_id", "at"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_user_id_at", table_name="audit_log")
