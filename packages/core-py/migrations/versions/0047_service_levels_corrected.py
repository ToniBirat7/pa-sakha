"""Service levels corrected: rituals that were due, and only captures owed a sorting.

Migration 0046 counted made rituals and how late each was, so a ritual the sweep never made,
the worst miss there is, did not count at all; and the weekly review, which takes the
evening's place on its day, was left out. Now every morning and evening slot of a person
with rituals on, whose hour fell inside the window after their account existed, is one case,
met when that day's ritual of that slot was made within fifteen minutes of its hour. Who had
rituals on is read as it is now: someone who turned them on during the window counts from
its start, and from when their account was onboarded (or made, without onboarding): a
morning before someone signed up could not have been made.

The capture level counted every event but chat messages and documents, and events stored by
the pilot bot and `POST /v1/events` are never sorted, so they could never be met. Now it
counts the events that have an extraction record: a capture writes one in its own
transaction (`dump.extract.record_queued`), so none is missed and nothing else is counted.

Revision ID: 0047
Revises: 0046
"""

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"

TURN = """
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
CAPTURE_0046 = """
  SELECT 'capture', count(*) FILTER (WHERE x.status IN ('done', 'skipped')
                                       AND x.finished_at <= e.occurred_at + interval '5 minutes'),
         count(*)
    FROM public.events e
    LEFT JOIN public.extractions x ON x.event_id = e.id
   WHERE e.source NOT IN ('chat', 'document')
     AND e.occurred_at >= service_levels.since AND e.occurred_at < service_levels.until
"""
CAPTURE = """
  SELECT 'capture', count(*) FILTER (WHERE x.status IN ('done', 'skipped')
                                       AND x.finished_at <= e.occurred_at + interval '5 minutes'),
         count(*)
    FROM public.events e
    JOIN public.extractions x ON x.event_id = e.id
   WHERE e.source NOT IN ('chat', 'document')
     AND e.occurred_at >= service_levels.since AND e.occurred_at < service_levels.until
"""
RITUAL_MADE = """
  SELECT 'ritual', count(*) FILTER (WHERE r.created_at <= (
           (r.local_day + CASE r.kind WHEN 'morning' THEN s.morning_at ELSE s.evening_at END)
           AT TIME ZONE s.timezone) + interval '15 minutes'),
         count(*)
    FROM public.rituals r
    JOIN public.user_settings s ON s.user_id = r.user_id
   WHERE r.kind IN ('morning', 'evening')
     AND r.created_at >= service_levels.since AND r.created_at < service_levels.until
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


def _define(capture: str, ritual: str) -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION service_levels(since timestamptz, until timestamptz)
        RETURNS TABLE (level text, met bigint, total bigint)
        {DEFINER} AS $$
          {TURN} UNION ALL {capture} UNION ALL {ritual}
        $$
        """
    )


def upgrade() -> None:
    _define(CAPTURE, RITUAL_DUE)


def downgrade() -> None:
    _define(CAPTURE_0046, RITUAL_MADE)
