"""Approvals say how they ended (ADR 0030): done or failed, written with the audit row.

Until now an approved action stayed "approved" whether or not it then ran, and its audit row
was a later transaction: a crash in between left an approval that looked finished with nothing
to show for it. Now "approved" means claimed and not yet known to have run; the run's outcome
and its audit row are written together as "done" or "failed", so a row still "approved"
minutes later is one that stalled and can be found.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

BEFORE = ("pending", "approved", "rejected", "expired")
AFTER = (*BEFORE, "done", "failed")


def _allow(values: tuple[str, ...]) -> None:
    op.drop_constraint("status", "approvals", type_="check")
    listed = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint("status", "approvals", f"status IN ({listed})")


def upgrade() -> None:
    _allow(AFTER)


def downgrade() -> None:
    op.execute("UPDATE approvals SET status = 'approved' WHERE status IN ('done', 'failed')")
    _allow(BEFORE)
