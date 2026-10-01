"""A message stays unanswered when only a nudge came after it (ADR 0030, report 24).

`unanswered_turns()` took a message as answered when anything at all came later in the
conversation. A morning plan or a reminder that landed after a lost message hid it for good.
Now only a reply (or a hold) to it, or the person's next message, counts.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
HEAD = """
        CREATE OR REPLACE FUNCTION unanswered_turns(waited interval, within interval)
        RETURNS TABLE (user_id uuid, message_id uuid, timezone text)
"""
BODY = """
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
                {only}
            )
          ORDER BY m.created_at
"""
REPLIES = "AND (later.role = 'user' OR later.kind IN ('chat', 'held', 'chat:late'))"


def upgrade() -> None:
    op.execute(f"{HEAD} {DEFINER} AS $$ {BODY.format(only=REPLIES)} $$")


def downgrade() -> None:
    op.execute(f"{HEAD} {DEFINER} AS $$ {BODY.format(only='')} $$")
