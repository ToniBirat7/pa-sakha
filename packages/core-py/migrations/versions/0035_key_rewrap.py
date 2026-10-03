"""Data keys wrapped again under a new root key (report 25 section 4.3).

When the root key changes (a new KMS key, not the yearly rotation inside one), every
person's data keys are unwrapped with the old root key and wrapped with the new one. No
content is rewritten. The rotator does it, so it may now change `wrapped_dek` and
`wrapper_key_id`; row-level security still binds it to one person at a time.

`rewrap_roster(key_id)` is a SECURITY DEFINER lookup: the ids of the people with a data key
that names another root key than the one given, and nothing else about them.

Revision ID: 0035
Revises: 0034
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

ROTATOR = "pa_sakha_rotator"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.execute(f"GRANT UPDATE (wrapped_dek, wrapper_key_id) ON user_keys TO {ROTATOR}")
    op.execute(
        f"""
        CREATE FUNCTION rewrap_roster(key_id text) RETURNS TABLE (user_id uuid) {DEFINER} AS $$
          SELECT DISTINCT k.user_id FROM public.user_keys k WHERE k.wrapper_key_id <> key_id
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION rewrap_roster(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION rewrap_roster(text) TO {ROTATOR}")


def downgrade() -> None:
    op.execute("DROP FUNCTION rewrap_roster(text)")
    op.execute(f"REVOKE UPDATE (wrapped_dek, wrapper_key_id) ON user_keys FROM {ROTATOR}")
