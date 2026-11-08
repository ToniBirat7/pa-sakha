"""A capture is given up after three failures, not after three tries of any kind.

`extractions.attempts` goes up on every write of a held or failed sorting (a hold for a busy
model counts as one), since the replay's workflow ids are numbered by it; the sweep gave a
capture up once `attempts` reached three on a failed row, so busy, busy, failed was given up
after one failure. `failures` counts the failed writes alone, and the sweep reads it through
`extractions_to_replay()`; `replayable_extractions()` stays for the code before it, until a
later migration drops it.
Captures given up before are each counted as having failed once, so those a hold pushed past
the limit are tried again. The limit is `pa_sakha_core.dump.extract.MAX_FAILED_ATTEMPTS`; a
test holds the two together.

Revision ID: 0076
Revises: 0075
"""

import sqlalchemy as sa
from alembic import op

revision = "0076"
down_revision = "0075"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
COLUMNS = (
    "user_id uuid, event_id uuid, status text, reason text, attempts integer,"
    " finished_at timestamptz, timezone text"
)
SELECT = "SELECT e.user_id, e.event_id, e.status, e.reason, e.attempts, e.finished_at, e.timezone"


CREATE = (
    "CREATE FUNCTION extractions_to_replay() RETURNS TABLE ("
    f"{COLUMNS}, failures integer) {DEFINER} AS $$"
    f" {SELECT}, e.failures FROM public.extractions e WHERE e.status IN ('held', 'failed')"
    " AND NOT (e.status = 'failed' AND e.failures >= 3) ORDER BY e.finished_at $$"
)


def upgrade() -> None:
    op.add_column(
        "extractions", sa.Column("failures", sa.Integer(), server_default="0", nullable=False)
    )
    op.execute("UPDATE extractions SET failures = 1 WHERE status = 'failed'")
    op.execute(f"GRANT UPDATE (failures) ON extractions TO {APP_ROLE}")
    # A new function beside the old: a process still on the code before this migration reads
    # `replayable_extractions()` with its seven columns until it is restarted.
    op.execute(CREATE)
    op.execute("REVOKE ALL ON FUNCTION extractions_to_replay() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION extractions_to_replay() TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION extractions_to_replay()")
    op.execute(f"REVOKE UPDATE (failures) ON extractions FROM {APP_ROLE}")
    op.drop_column("extractions", "failures")
