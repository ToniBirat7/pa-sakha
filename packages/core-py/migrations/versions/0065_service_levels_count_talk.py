"""Service levels that count Talk as it works.

The turn level (0047) took a message as answered in its turn only when the next message was an
assistant reply of kind `chat`, so every exchange Talk's front answered itself (`chat:live`)
counted as a miss. The capture level wants a capture sorted within five minutes of when it
was said, and a stretch of Talk is dated by its first words and read once the person has been
quiet, on purpose, as chat is, which was already left out; so every stretch counted as late.
Both made the hourly watch's alert a false one for anyone who talks to Sakha.

Revision ID: 0065
Revises: 0064
"""

from alembic import op

revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"

TURN = """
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
TURN_0047 = """
  SELECT 'turn', count(*) FILTER (WHERE (
           SELECT a.role = 'assistant' AND a.kind = 'chat'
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
CAPTURE_0047 = """
  SELECT 'capture', count(*) FILTER (WHERE x.status IN ('done', 'skipped')
                                       AND x.finished_at <= e.occurred_at + interval '5 minutes'),
         count(*)
    FROM public.events e
    JOIN public.extractions x ON x.event_id = e.id
   WHERE e.source NOT IN ('chat', 'document')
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


def _define(turn: str, capture: str) -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION service_levels(since timestamptz, until timestamptz)
        RETURNS TABLE (level text, met bigint, total bigint)
        {DEFINER} AS $$
          {turn} UNION ALL {capture} UNION ALL {RITUAL_DUE}
        $$
        """
    )


def upgrade() -> None:
    _define(TURN, CAPTURE)


def downgrade() -> None:
    _define(TURN_0047, CAPTURE_0047)
