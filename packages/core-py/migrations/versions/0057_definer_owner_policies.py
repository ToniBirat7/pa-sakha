"""Let definer functions read what they read when their owner cannot bypass RLS.

On RDS the migration owner has no BYPASSRLS, so under FORCE ROW LEVEL SECURITY a
SECURITY DEFINER function saw no rows outside a person's app.user_id: every roster
came back empty. The owner can turn RLS off on its own tables anyway, so a policy for
it hides nothing from it; the app's role stays limited to its person. The triples are
test_definer_owner_rls.py's (K19).

Revision ID: 0057
Revises: 0056
"""

import sqlalchemy as sa
from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None

READ = (
    "attachments",
    "connections",
    "consolidation_runs",
    "debug_captures",
    "episodes",
    "events",
    "extractions",
    "fact_versions",
    "facts",
    "items",
    "messages",
    "model_calls",
    "nudges",
    "pilot_participants",
    "pilot_rituals",
    "reply_reports",
    "rituals",
    "user_daily_spend",
    "user_keys",
    "user_settings",
    "users",
)
DELETE = ("debug_captures", "model_calls", "user_daily_spend")


def upgrade() -> None:
    owner = op.get_bind().scalar(sa.text("SELECT current_user"))
    quoted_owner = op.get_bind().dialect.identifier_preparer.quote(owner)
    for table in READ:
        op.execute(
            f"CREATE POLICY {table}_definer_read ON {table} "
            f"FOR SELECT TO {quoted_owner} USING (true)"
        )
    for table in DELETE:
        op.execute(
            f"CREATE POLICY {table}_definer_delete ON {table} "
            f"FOR DELETE TO {quoted_owner} USING (true)"
        )


def downgrade() -> None:
    for table in DELETE:
        op.execute(f"DROP POLICY {table}_definer_delete ON {table}")
    for table in READ:
        op.execute(f"DROP POLICY {table}_definer_read ON {table}")
