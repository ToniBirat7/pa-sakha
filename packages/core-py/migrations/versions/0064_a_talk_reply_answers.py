"""A reply Talk's front gave answers the message, for the sweeps too.

Talk's front answers some things itself and stores the reply with kind `chat:live`
(`chat.keep_exchange`). `unanswered_turns()` (0029) and `cut_off_turns()` (0049) count only
`chat`, `held` and `chat:late` as replies, so a Talk session that ended on such an exchange
left the person's words looking unanswered, and the sweep answered them a second time minutes
later (once on the founder's account, 2026-11-04). Both now count `chat:live` too.

Revision ID: 0064
Revises: 0063
"""

from alembic import op

revision = "0064"
down_revision = "0063"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
BEFORE = "('chat', 'held', 'chat:late')"
NOW = "('chat', 'held', 'chat:late', 'chat:live')"


def _unanswered(kinds: str) -> str:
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
                AND (later.role = 'user' OR later.kind IN {kinds})
            )
          ORDER BY m.created_at
        $$
    """


def _cut_off(kinds: str) -> str:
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
                AND (later.role = 'user' OR later.kind IN {kinds})
            )
          ORDER BY m.created_at
        $$
    """


def upgrade() -> None:
    op.execute(_unanswered(NOW))
    op.execute(_cut_off(NOW))


def downgrade() -> None:
    op.execute(_unanswered(BEFORE))
    op.execute(_cut_off(BEFORE))
