"""Three service levels, counted across everyone (report 19 row 20, #126).

- turn: a person's chat message got its answer in its own turn, not "I will answer later"
  and not nothing;
- capture: a capture was sorted within five minutes of being taken;
- ritual: a morning plan or an evening check-in was made within fifteen minutes of its hour.

Counting them reads every person's rows, which row security forbids the app role, so this runs
as the table owner and returns two counts per level, never a user id or a row, like the other
rosters. The app's hourly watch and `python -m pa_sakha_core.ops levels` both call it.

Revision ID: 0046
Revises: 0045
"""

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
REPORTING = "pa_sakha_reporting"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE FUNCTION service_levels(since timestamptz, until timestamptz)
        RETURNS TABLE (level text, met bigint, total bigint)
        {DEFINER} AS $$
          SELECT 'turn', count(*) FILTER (WHERE (
                   SELECT a.role = 'assistant' AND a.kind = 'chat'
                     FROM public.messages a
                    WHERE a.user_id = u.user_id AND (a.created_at, a.id) > (u.created_at, u.id)
                    ORDER BY a.created_at, a.id LIMIT 1) IS TRUE),
                 count(*)
            FROM public.messages u
           WHERE u.role = 'user' AND u.kind = 'chat'
             AND u.created_at >= service_levels.since AND u.created_at < service_levels.until
          UNION ALL
          SELECT 'capture', count(*) FILTER (WHERE x.status IN ('done', 'skipped')
                                               AND x.finished_at <= e.occurred_at
                                                                    + interval '5 minutes'),
                 count(*)
            FROM public.events e
            LEFT JOIN public.extractions x ON x.event_id = e.id
           WHERE e.source NOT IN ('chat', 'document')
             AND e.occurred_at >= service_levels.since AND e.occurred_at < service_levels.until
          UNION ALL
          SELECT 'ritual', count(*) FILTER (WHERE r.created_at <= (
                   (r.local_day + CASE r.kind WHEN 'morning' THEN s.morning_at
                                              ELSE s.evening_at END)
                   AT TIME ZONE s.timezone) + interval '15 minutes'),
                 count(*)
            FROM public.rituals r
            JOIN public.user_settings s ON s.user_id = r.user_id
           WHERE r.kind IN ('morning', 'evening')
             AND r.created_at >= service_levels.since AND r.created_at < service_levels.until
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION service_levels(timestamptz, timestamptz) FROM PUBLIC")
    for role in (APP_ROLE, REPORTING):
        op.execute(f"GRANT EXECUTE ON FUNCTION service_levels(timestamptz, timestamptz) TO {role}")


def downgrade() -> None:
    op.execute("DROP FUNCTION service_levels(timestamptz, timestamptz)")
