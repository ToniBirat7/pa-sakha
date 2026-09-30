"""A per-user memory version (ADR 0026, #115): the retrieval cache's freshness check.

Retrieval keeps each user's decrypted facts in process memory and must know, in one cheap
read, whether they changed. `users.memory_version` takes a new value from a sequence on every
insert, delete or meaningful update of the user's facts or entities; `use_count` and
`last_used_at`, which every retrieval touches, do not count. A sequence never hands out a
value twice, so a write that rolls back cannot leave a version that a later write reuses.

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
FACT_COLUMNS = (
    "kind, trust, status, scope, confidence, subject_entity_id, object_entity_id, valid_from, "
    "valid_to, superseded_by, content"
)


def upgrade() -> None:
    op.execute("CREATE SEQUENCE memory_versions")
    op.execute(f"GRANT USAGE ON SEQUENCE memory_versions TO {APP_ROLE}")
    op.add_column(
        "users", sa.Column("memory_version", sa.BigInteger(), server_default="0", nullable=False)
    )
    op.execute(f"GRANT UPDATE (memory_version) ON users TO {APP_ROLE}")
    # Invoker rights: row-level security limits the update to the writer's own user row.
    op.execute(
        """
        CREATE FUNCTION bump_memory_version() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
          owner uuid;
        BEGIN
          IF TG_OP = 'DELETE' THEN
            owner := OLD.user_id;
          ELSE
            owner := NEW.user_id;
          END IF;
          UPDATE public.users SET memory_version = nextval('public.memory_versions')
          WHERE id = owner;
          RETURN NULL;
        END $$
        """
    )
    for table, update_of in (("facts", f" OF {FACT_COLUMNS}"), ("entities", "")):
        op.execute(
            f"""
            CREATE TRIGGER {table}_bump_memory_version
            AFTER INSERT OR DELETE OR UPDATE{update_of} ON {table}
            FOR EACH ROW EXECUTE FUNCTION bump_memory_version()
            """
        )


def downgrade() -> None:
    op.execute("DROP TRIGGER entities_bump_memory_version ON entities")
    op.execute("DROP TRIGGER facts_bump_memory_version ON facts")
    op.execute("DROP FUNCTION bump_memory_version()")
    op.execute(f"REVOKE UPDATE (memory_version) ON users FROM {APP_ROLE}")
    op.drop_column("users", "memory_version")
    op.execute("DROP SEQUENCE memory_versions")
