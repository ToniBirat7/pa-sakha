"""Agent safety tables (#35, ADR 0010): approvals and an append-only audit log.

Arguments (recipient, content) are sealed under the user's key. The app role can insert and
read audit rows but has no UPDATE or DELETE on them; they go only with the account.

Revision ID: 0009
Revises: 0008
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def _in(column: str, values: tuple[str, ...]) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")", name=column
    )


def _user() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def _ts(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("tool", sa.Text(), nullable=False),
        sa.Column("schema_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("tainted", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        _ts("created_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _in("status", ("pending", "approved", "rejected", "expired")),
    )
    op.create_index("ix_approvals_user_id", "approvals", ["user_id"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        _ts("at"),
        sa.Column("tool", sa.Text(), nullable=False),
        sa.Column("tier", sa.Text(), nullable=False),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("approver", sa.Text(), nullable=False),
        sa.Column("model", sa.Text()),
        sa.Column("tainted", sa.Boolean(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), sa.ForeignKey("approvals.id", ondelete="SET NULL")),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _in("outcome", ("executed", "failed", "denied", "pending", "rejected")),
    )
    op.create_index("ix_audit_log_user_id", "audit_log", ["user_id"])

    grants = {"approvals": "SELECT, INSERT, DELETE", "audit_log": "SELECT, INSERT"}
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (status, decided_at) ON approvals TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("approvals")
