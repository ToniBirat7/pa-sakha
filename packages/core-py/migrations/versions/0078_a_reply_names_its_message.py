"""The turn level counts a message as answered when a reply names it.

The turn level (0065) took a message as answered only when the very next message was a chat
reply, so a person who wrote again before the first reply landed (up to three turns run at
once, `turns.MOST_TURNS`) had the first message counted as missed, and the hourly watch's
alert went off for nothing. Every reply names the message it answers in `messages.turn_id`
(0071): a message is answered when a `chat` or `chat:live` reply names it, and the rule of the
next message stays only for one no reply names (kept before the column, or by a Talk exchange
before it named its message). The function returns the same columns, so a process still on
the code before this migration reads it as before.

Revision ID: 0078
Revises: 0077
"""

from alembic import op

revision = "0078"
down_revision = "0077"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
REPLIES = "('chat', 'held', 'chat:late', 'chat:live', 'chat:task')"  # `chat.REPLIES`

TURN = f"""
  SELECT 'turn', count(*) FILTER (WHERE CASE
           WHEN EXISTS (
             SELECT 1 FROM public.messages r
              WHERE r.turn_id = u.id AND r.user_id = u.user_id AND r.role = 'assistant'
                AND r.kind IN {REPLIES})
           THEN EXISTS (
             SELECT 1 FROM public.messages r
              WHERE r.turn_id = u.id AND r.user_id = u.user_id AND r.role = 'assistant'
                AND r.kind IN ('chat', 'chat:live'))
           ELSE (
             SELECT a.role = 'assistant' AND a.kind IN ('chat', 'chat:live')
               FROM public.messages a
              WHERE a.user_id = u.user_id AND (a.created_at, a.id) > (u.created_at, u.id)
              ORDER BY a.created_at, a.id LIMIT 1) IS TRUE
         END),
         count(*)
    FROM public.messages u
   WHERE u.role = 'user' AND u.kind = 'chat'
     AND u.created_at >= service_levels.since AND u.created_at < service_levels.until
"""
TURN_0065 = """
  SELECT 'turn', count(*) FILTER (WHERE (
           SELECT a.role = 'assistant' AND a.kind IN ('chat', 'chat:live')
             FROM public.messages a
            WHERE a.user_id = u.user_id AND (a.created_at, a.id) > (u.created_at, u.id)
            ORDER BY a.created_at, a.id LIMIT 1) IS TRUE),
         count(*)
    FROM public.messages u
   WHERE u.role = 'user' AND u.kind = 'chat'
     AND u.created_at >= service_levels.since AND u.created_at < service_levels.until
"""
CAPTURE = """
  SELECT 'capture', count(*) FILTER (WHERE x.status IN ('done', 'skipped')
                                       AND x.finished_at <= e.occurred_at + interval '5 minutes'),
         count(*)
    FROM public.events e
    JOIN public.extractions x ON x.event_id = e.id
   WHERE e.source NOT IN ('chat', 'talk', 'document')
     AND e.occurred_at >= service_levels.since AND e.occurred_at < service_levels.until
"""
RITUAL_DUE = """
  SELECT 'ritual', count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM public.rituals r
            WHERE r.user_id = slot.user_id AND r.local_day = slot.day
              AND (r.kind = 'morning') = (slot.name = 'morning')
              AND r.created_at <= slot.due + interval '15 minutes')),
         count(*)
    FROM (
      SELECT s.user_id, d.day, t.name,
             (d.day + CASE t.name WHEN 'morning' THEN s.morning_at ELSE s.evening_at END)
               AT TIME ZONE s.timezone AS due,
             greatest(u.created_at, coalesce(s.onboarded_at, u.created_at)) AS since
        FROM public.user_settings s
        JOIN public.users u ON u.id = s.user_id
        CROSS JOIN LATERAL (
          SELECT g::date AS day FROM generate_series(
            (service_levels.since AT TIME ZONE s.timezone)::date - 1,
            (service_levels.until AT TIME ZONE s.timezone)::date, interval '1 day') g) d
        CROSS JOIN (VALUES ('morning'), ('evening')) t(name)
       WHERE s.rituals_on) slot
   WHERE slot.due >= service_levels.since
     AND slot.due < service_levels.until - interval '15 minutes'
     AND slot.due > slot.since
"""


def _define(turn: str) -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION service_levels(since timestamptz, until timestamptz)
        RETURNS TABLE (level text, met bigint, total bigint)
        {DEFINER} AS $$
          {turn} UNION ALL {CAPTURE} UNION ALL {RITUAL_DUE}
        $$
        """
    )


def upgrade() -> None:
    # The replies that name a message, found without reading the person's whole history.
    with op.get_context().autocommit_block():
        op.execute(
            "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_messages_turn_id ON messages (turn_id)"
            " WHERE turn_id IS NOT NULL"
        )
    _define(TURN)


def downgrade() -> None:
    _define(TURN_0065)
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS ix_messages_turn_id")
