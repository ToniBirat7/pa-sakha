"""Indexes for deletes and for the sweeps, and a roster of rituals already made (report 29).

Eleven foreign keys had no index on the referencing column, so deleting a parent row made
Postgres read the whole child table, everyone's rows, once per deleted row (G1). Three
sweeps that read across everyone had no index for what they filter on (G2).

`made_rituals(since)` is a SECURITY DEFINER lookup for the ritual sweep: who has which ritual
for a local day from `since` on, and nothing of its content. With it the sweep queues only
what is not made yet, so its workflow ids can change over the day and a ritual that failed
is tried again (L1, G3).

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"

# Table and referencing column of each foreign key that had no index.
REFERENCES = (
    ("attachments", "event_id"),
    ("audit_log", "approval_id"),
    ("debug_captures", "consent_id"),
    ("debug_reads", "capture_id"),
    ("document_chunks", "user_id"),
    ("facts", "object_entity_id"),
    ("facts", "subject_entity_id"),
    ("facts", "superseded_by"),
    ("items", "person_entity_id"),
    ("pages", "anchor"),
    ("pages", "goal_id"),
)
TO_REMIND = "status = 'open' AND remind_at IS NOT NULL"
TO_REPLAY = "status IN ('held', 'failed')"


def upgrade() -> None:
    for table, column in REFERENCES:
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index("ix_facts_user_id_updated_at", "facts", ["user_id", "updated_at"])
    op.create_index("ix_events_user_id_occurred_at", "events", ["user_id", "occurred_at"])
    op.create_index(
        "ix_items_remind_at", "items", ["remind_at"], postgresql_where=sa.text(TO_REMIND)
    )
    op.create_index(
        "ix_extractions_to_replay",
        "extractions",
        ["finished_at"],
        postgresql_where=sa.text(TO_REPLAY),
    )
    op.create_index("ix_rituals_local_day", "rituals", ["local_day"])
    op.execute(
        f"""
        CREATE FUNCTION made_rituals(since date)
        RETURNS TABLE (user_id uuid, kind text, local_day date) {DEFINER} AS $$
          SELECT r.user_id, r.kind, r.local_day FROM public.rituals r WHERE r.local_day >= since
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION made_rituals(date) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION made_rituals(date) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION made_rituals(date)")
    op.drop_index("ix_rituals_local_day", table_name="rituals")
    op.drop_index("ix_extractions_to_replay", table_name="extractions")
    op.drop_index("ix_items_remind_at", table_name="items")
    op.drop_index("ix_events_user_id_occurred_at", table_name="events")
    op.drop_index("ix_facts_user_id_updated_at", table_name="facts")
    for table, column in reversed(REFERENCES):
        op.drop_index(f"ix_{table}_{column}", table_name=table)
