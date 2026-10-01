"""A sealed retrieval index per user (ADR 0026 step two, #115).

`memory_index_segments` holds one row per user: their active and pending facts, already
tokenized, sealed with the user's key and stamped with the memory version it was built at.
A process that does not hold the user's memory loads it instead of decrypting and tokenizing
every fact, then applies what changed since: `facts.changed_version` and
`entities.changed_version` take a value from the same sequence as `users.memory_version` on
every insert or meaningful update, so "changed since version V" is one indexed read.

A delete leaves no row to read, and what a person deleted must not stay in a blob: deleting
a fact or an entity drops the user's segment. The trigger takes the user's row lock first, as
the writer of a segment does, so a segment built before the delete is never stored after it.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
# The columns retrieval reads, as in migration 0020: `use_count` and `last_used_at` stay out.
FACT_COLUMNS = (
    "kind, trust, status, scope, confidence, subject_entity_id, object_entity_id, valid_from, "
    "valid_to, superseded_by, content"
)
TABLE = "memory_index_segments"


def upgrade() -> None:
    for table in ("facts", "entities"):
        op.add_column(
            table,
            sa.Column("changed_version", sa.BigInteger(), server_default="0", nullable=False),
        )
    op.create_index("ix_facts_user_id_changed_version", "facts", ["user_id", "changed_version"])
    op.execute(
        """
        CREATE FUNCTION stamp_changed_version() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          NEW.changed_version := nextval('public.memory_versions');
          RETURN NEW;
        END $$
        """
    )
    for table, update_of in (("facts", f" OF {FACT_COLUMNS}"), ("entities", "")):
        op.execute(
            f"""
            CREATE TRIGGER {table}_stamp_changed_version
            BEFORE INSERT OR UPDATE{update_of} ON {table}
            FOR EACH ROW EXECUTE FUNCTION stamp_changed_version()
            """
        )
    op.create_table(
        TABLE,
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("id", sa.Uuid(), nullable=False),  # what the sealed content is bound to
        sa.Column("version", sa.BigInteger(), nullable=False),
        # A fingerprint of the code that tokenized it: a segment from other code is not read.
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("facts", sa.Integer(), nullable=False),
        sa.Column(
            "built_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {TABLE}_owner ON {TABLE} USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLE} TO {APP_ROLE}")
    # Invoker rights, like bump_memory_version: row-level security keeps it to the owner.
    op.execute(
        f"""
        CREATE FUNCTION drop_memory_index() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          PERFORM 1 FROM public.users WHERE id = OLD.user_id FOR UPDATE;
          DELETE FROM public.{TABLE} WHERE user_id = OLD.user_id;
          RETURN NULL;
        END $$
        """
    )
    for table in ("facts", "entities"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_drop_memory_index
            AFTER DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION drop_memory_index()
            """
        )


def downgrade() -> None:
    for table in ("entities", "facts"):
        op.execute(f"DROP TRIGGER {table}_drop_memory_index ON {table}")
    op.execute("DROP FUNCTION drop_memory_index()")
    op.drop_table(TABLE)
    for table in ("entities", "facts"):
        op.execute(f"DROP TRIGGER {table}_stamp_changed_version ON {table}")
    op.execute("DROP FUNCTION stamp_changed_version()")
    op.drop_index("ix_facts_user_id_changed_version", table_name="facts")
    for table in ("entities", "facts"):
        op.drop_column(table, "changed_version")
