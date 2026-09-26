"""Replay held and failed extractions (#28): time zone and attempts, and a narrow lookup.

`replayable_extractions()` is a SECURITY DEFINER function so the sweeper can find held and
failed extractions across users; it returns ids, status codes, counts of attempts and time
zones, never content.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.add_column("extractions", sa.Column("timezone", sa.Text()))
    op.add_column(
        "extractions", sa.Column("attempts", sa.Integer(), server_default="1", nullable=False)
    )
    op.execute(
        "GRANT UPDATE (status, reason, tasks, reminders, commitments, notes, facts, dropped,"
        f" timezone, attempts, finished_at) ON extractions TO {APP_ROLE}"
    )
    op.execute(
        f"""
        CREATE FUNCTION replayable_extractions()
        RETURNS TABLE (user_id uuid, event_id uuid, status text, reason text, attempts integer,
                       finished_at timestamptz, timezone text)
        {DEFINER} AS $$
          SELECT e.user_id, e.event_id, e.status, e.reason, e.attempts, e.finished_at,
                 e.timezone
          FROM public.extractions e
          WHERE e.status IN ('held', 'failed')
          ORDER BY e.finished_at
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION replayable_extractions() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION replayable_extractions() TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION replayable_extractions()")
    op.execute(
        "REVOKE UPDATE (status, reason, tasks, reminders, commitments, notes, facts, dropped,"
        f" timezone, attempts, finished_at) ON extractions FROM {APP_ROLE}"
    )
    op.drop_column("extractions", "attempts")
    op.drop_column("extractions", "timezone")
