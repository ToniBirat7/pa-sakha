"""An old data key destroyed once everything it sealed is sealed again (report 25 section
4.10, A-47).

`user_keys.resealed_at` is set on a superseded version when a check found nothing left under
it, in the database or among the uploaded files, and everything opened with the current key
alone. The version is kept 30 days from then (A-47), so a row that was missed can still be
found and a backup from before the rotation still restores to something the files match.

The rotator may delete a key version, and only one that is superseded and marked so: a
restrictive policy holds that, whatever the job's code does, so the role can never delete a
person's current key. Deleting every key of a person stays what account deletion does, as
the app role.

The index segment's `id` is granted to it as well: a segment is bound to its id, and the
last check opens it.

`rotation_roster()` is a SECURITY DEFINER lookup for the job that finishes rotations: the
ids of the people with a superseded key version, and nothing else about them.

Revision ID: 0034
Revises: 0033
"""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

ROTATOR = "pa_sakha_rotator"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.add_column("user_keys", sa.Column("resealed_at", sa.DateTime(timezone=True)))
    op.execute(f"GRANT UPDATE (resealed_at) ON user_keys TO {ROTATOR}")
    op.execute(f"GRANT DELETE ON user_keys TO {ROTATOR}")
    op.execute(
        f"""
        CREATE POLICY rotator_deletes_only_what_is_sealed_again ON user_keys
          AS RESTRICTIVE FOR DELETE TO {ROTATOR}
          USING (superseded_at IS NOT NULL AND resealed_at IS NOT NULL)
        """
    )
    op.execute(f"GRANT SELECT (id) ON memory_index_segments TO {ROTATOR}")
    op.execute(
        f"""
        CREATE FUNCTION rotation_roster() RETURNS TABLE (user_id uuid) {DEFINER} AS $$
          SELECT DISTINCT k.user_id FROM public.user_keys k WHERE k.superseded_at IS NOT NULL
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION rotation_roster() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION rotation_roster() TO {ROTATOR}")


def downgrade() -> None:
    op.execute("DROP FUNCTION rotation_roster()")
    op.execute(f"REVOKE SELECT (id) ON memory_index_segments FROM {ROTATOR}")
    op.execute("DROP POLICY rotator_deletes_only_what_is_sealed_again ON user_keys")
    op.execute(f"REVOKE DELETE ON user_keys FROM {ROTATOR}")
    op.execute(f"REVOKE UPDATE (resealed_at) ON user_keys FROM {ROTATOR}")
    op.drop_column("user_keys", "resealed_at")
