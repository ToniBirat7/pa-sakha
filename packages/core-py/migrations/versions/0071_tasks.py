"""Tasks: work the brain does beside the conversation (report 52 section 4, replan step 1.1).

A turn that Talk's front was told is under way runs on as a task: one past the process's
limit on turns at once is queued and run by a workflow, and one past Talk's cap is listed
while it runs. The row keeps what the task is about and what it said sealed with the person's
key; its kind, status, source and times are in the clear. Row-level security is enabled and
forced; the rotator reads and rewrites the sealed column.

A task's reply is a message of kind `chat:task`, and it can land after the person has said
more, so it names the message it answers: `messages.turn_id`, filled in by the column default
for every reply from here on (ADR 0030, A-46). The lookups that find a message no reply
followed (0029, 0049, 0064) count such a reply only for the message it names.

Revision ID: 0071
Revises: 0070
"""

import sqlalchemy as sa
from alembic import op

revision = "0071"
down_revision = "0070"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
REPLIES = "('chat', 'held', 'chat:late', 'chat:live')"
BEFORE = f"(later.role = 'user' OR later.kind IN {REPLIES})"
NOW = (
    f"(later.role = 'user' OR later.kind IN {REPLIES}"
    " OR (later.kind = 'chat:task' AND later.turn_id = m.id))"
)


def _unanswered(answered: str) -> str:
    return f"""
        CREATE OR REPLACE FUNCTION unanswered_turns(waited interval, within interval)
        RETURNS TABLE (user_id uuid, message_id uuid, timezone text)
        {DEFINER} AS $$
          SELECT m.user_id, m.id, s.timezone
          FROM public.messages m
          LEFT JOIN public.user_settings s ON s.user_id = m.user_id
          WHERE m.role = 'user'
            AND m.created_at <= now() - waited
            AND m.created_at > now() - within
            AND NOT EXISTS (
              SELECT 1 FROM public.messages later
              WHERE later.user_id = m.user_id
                AND (later.created_at, later.id) > (m.created_at, m.id)
                AND {answered}
            )
          ORDER BY m.created_at
        $$
    """


def _cut_off(answered: str) -> str:
    return f"""
        CREATE OR REPLACE FUNCTION cut_off_turns(within interval, not_by text)
        RETURNS TABLE (user_id uuid, message_id uuid, timezone text, taken_by text)
        {DEFINER} AS $$
          SELECT m.user_id, m.id, s.timezone, m.taken_by
          FROM public.messages m
          LEFT JOIN public.user_settings s ON s.user_id = m.user_id
          WHERE m.role = 'user'
            AND m.created_at > now() - within
            AND m.taken_by IS NOT NULL
            AND m.taken_by <> not_by
            AND NOT EXISTS (
              SELECT 1 FROM public.messages later
              WHERE later.user_id = m.user_id
                AND (later.created_at, later.id) > (m.created_at, m.id)
                AND {answered}
            )
          ORDER BY m.created_at
        $$
    """


def upgrade() -> None:
    op.add_column("messages", sa.Column("turn_id", sa.Uuid(), nullable=True))
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="queued", nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("tainted", sa.Boolean(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=True),
        sa.Column("workflow_id", sa.Text(), nullable=True),
        sa.Column("reply_id", sa.Uuid(), nullable=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('turn', 'plan', 'search', 'read')", name="kind"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'held', 'needs_approval', 'failed')",
            name="status",
        ),
        sa.CheckConstraint("source IN ('talk', 'chat')", name="source"),
    )
    op.create_index("ix_tasks_user_id_status", "tasks", ["user_id", "status"])
    op.execute("ALTER TABLE tasks ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tasks FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY tasks_owner ON tasks USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT ON tasks TO {APP_ROLE}")
    op.execute(
        f"GRANT UPDATE (status, workflow_id, reply_id, content, finished_at) ON tasks TO {APP_ROLE}"
    )
    op.execute(f"GRANT SELECT (user_id, id, content) ON tasks TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (content) ON tasks TO {ROTATOR}")
    op.execute(_unanswered(NOW))
    op.execute(_cut_off(NOW))


def downgrade() -> None:
    op.execute(_unanswered(BEFORE))
    op.execute(_cut_off(BEFORE))
    op.drop_table("tasks")
    op.drop_column("messages", "turn_id")
