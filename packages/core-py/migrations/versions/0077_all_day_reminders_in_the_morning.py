"""An all-day item's reminder rings on the morning of its day, not at its local midnight.

An all-day item's `due_at` is local midnight, and its reminder was set to the same moment, so
it rang in the night (`dump.extract.remind_for` now puts it at 08:00 local). Reminders still
to come that were set that way move to the morning: eight hours after local midnight is eight
in the morning in every zone the beta's people live in, which keep no summer time.

Revision ID: 0077
Revises: 0076
"""

from alembic import op

revision = "0077"
down_revision = "0076"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE items SET remind_at = remind_at + interval '8 hours'"
        " WHERE all_day AND remind_at = due_at AND remind_at > now()"
        " AND status = 'open'"
    )


def downgrade() -> None:
    pass  # a reminder in the morning is not moved back into the night
