"""Task contexts (report 57 section 3.3, step 3.2 of the evening replan): the shared record of
a task as the planner understands it, which the turn reads and the person confirms.

In the clear: the status, the version each write carries, whether it was built in a tainted
turn, the capture and the messages it reads (ids), and the question currently asked. Sealed
with the person's key: the goal as understood, the assumptions with their status, the ranked
questions, the proposed steps and what Sakha will not do. Row-level security is enabled and
forced; the rotator reads and rewrites the sealed column. Every write carries the version it
read and is refused when the row moved (the optimistic check of ADR 0024).

Revision ID: 0074
Revises: 0073
"""

import sqlalchemy as sa
from alembic import op

revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
STATUSES = "('drafting', 'asking', 'ready', 'confirmed', 'promoted', 'dropped')"


def upgrade() -> None:
    op.create_table(
        "task_contexts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default="drafting", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("tainted", sa.Boolean(), nullable=False),
        sa.Column("capture_id", sa.Uuid(), nullable=True),
        sa.Column(
            "message_ids", sa.ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column(
            "question_id",
            sa.Uuid(),
            sa.ForeignKey("questions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("turn_id", sa.Uuid(), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(f"status IN {STATUSES}", name="status"),
    )
    op.create_index("ix_task_contexts_user_id_status", "task_contexts", ["user_id", "status"])
    op.create_index("ix_task_contexts_question_id", "task_contexts", ["question_id"])
    op.execute("ALTER TABLE task_contexts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE task_contexts FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY task_contexts_owner ON task_contexts USING (user_id = {CURRENT_USER})"
    )
    op.execute(f"GRANT SELECT, INSERT ON task_contexts TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (status, version, tainted, capture_id, message_ids, question_id, "
        f"content, updated_at) ON task_contexts TO {APP_ROLE}"
    )
    op.execute(f"GRANT SELECT (user_id, id, content) ON task_contexts TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (content) ON task_contexts TO {ROTATOR}")


def downgrade() -> None:
    op.drop_table("task_contexts")
