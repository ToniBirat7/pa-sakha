"""The messages a process took and left unanswered, for another process to answer.

`unanswered_turns()` waits five minutes before it calls a message unanswered, since the turn
may still be running. A message stored with the id of the process that took it (migration
0048) need not wait when that process is gone. `cut_off_turns()` returns the recent messages
with no reply and who took each, ids and a time zone and no content; whether a taker is
alive is asked of its lock, not here.

Revision ID: 0049
Revises: 0048
"""

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
SIGNATURE = "cut_off_turns(interval, text)"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE FUNCTION cut_off_turns(within interval, not_by text)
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
                AND (later.role = 'user' OR later.kind IN ('chat', 'held', 'chat:late'))
            )
          ORDER BY m.created_at
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SIGNATURE}")
