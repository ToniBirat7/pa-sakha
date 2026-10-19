"""Name the writer of each extracted episode for a bad deploy revert (ADR 0030).

Revision ID: 0053
Revises: 0052
"""

import sqlalchemy as sa
from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.add_column("episodes", sa.Column("registry_version", sa.Integer(), nullable=True))
    op.add_column("episodes", sa.Column("prompt", sa.Text(), nullable=True))
    op.execute(f"GRANT UPDATE (registry_version, prompt) ON episodes TO {APP_ROLE}")
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION revert_roster(registry_version integer, prompt text)
        RETURNS TABLE (user_id uuid)
        {DEFINER} AS $$
          SELECT v.user_id FROM public.fact_versions v
          WHERE (revert_roster.registry_version IS NULL
                 OR v.registry_version = revert_roster.registry_version)
            AND (revert_roster.prompt IS NULL OR v.prompt = revert_roster.prompt)
            AND (revert_roster.registry_version IS NOT NULL OR revert_roster.prompt IS NOT NULL)
          UNION
          SELECT e.user_id FROM public.episodes e
          WHERE (revert_roster.registry_version IS NULL
                 OR e.registry_version = revert_roster.registry_version)
            AND (revert_roster.prompt IS NULL OR e.prompt = revert_roster.prompt)
            AND (revert_roster.registry_version IS NOT NULL OR revert_roster.prompt IS NOT NULL)
        $$
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION revert_roster(registry_version integer, prompt text)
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
    op.drop_column("episodes", "prompt")
    op.drop_column("episodes", "registry_version")
