"""Who has facts a given model writer wrote, for the revert command (ADR 0030).

Every fact version records the registry version and the hash of the instructions a model
wrote it under (migration 0030), so a bad prompt or model can be sent back for one person or
all. Finding "all" crosses people, which row security forbids the app role: this lookup runs
as the table's owner and returns user ids only, like the other rosters. The revert itself
runs per person, inside that person's session.

Revision ID: 0043
Revises: 0042
"""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.execute(
        f"""
        CREATE FUNCTION revert_roster(registry_version integer, prompt text)
        RETURNS TABLE (user_id uuid)
        {DEFINER} AS $$
          SELECT DISTINCT v.user_id FROM public.fact_versions v
          WHERE (revert_roster.registry_version IS NULL
                 OR v.registry_version = revert_roster.registry_version)
            AND (revert_roster.prompt IS NULL OR v.prompt = revert_roster.prompt)
            AND (revert_roster.registry_version IS NOT NULL OR revert_roster.prompt IS NOT NULL)
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION revert_roster(integer, text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION revert_roster(integer, text) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION revert_roster(integer, text)")
