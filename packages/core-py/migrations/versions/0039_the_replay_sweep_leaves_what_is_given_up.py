"""The replay sweep no longer reads the captures it has given up on (report 29, G2).

A sorting that failed three times is not tried again, yet `replayable_extractions()` went on
returning its row to every sweep, every ten minutes, for good: the list a sweep reads grew
with every capture ever given up on. The function now leaves those out. The limit is the
one in `pa_sakha_core.dump.extract.MAX_FAILED_ATTEMPTS`; a test holds the two together.

Revision ID: 0039
Revises: 0038
"""

from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
RETURNS = (
    "RETURNS TABLE (user_id uuid, event_id uuid, status text, reason text, attempts integer,"
    " finished_at timestamptz, timezone text)"
)
SELECT = (
    "SELECT e.user_id, e.event_id, e.status, e.reason, e.attempts, e.finished_at, e.timezone"
    " FROM public.extractions e WHERE e.status IN ('held', 'failed')"
)


def upgrade() -> None:
    op.execute(
        f"CREATE OR REPLACE FUNCTION replayable_extractions() {RETURNS} {DEFINER} AS $$"
        f" {SELECT} AND NOT (e.status = 'failed' AND e.attempts >= 3)"
        " ORDER BY e.finished_at $$"
    )


def downgrade() -> None:
    op.execute(
        f"CREATE OR REPLACE FUNCTION replayable_extractions() {RETURNS} {DEFINER} AS $$"
        f" {SELECT} ORDER BY e.finished_at $$"
    )
