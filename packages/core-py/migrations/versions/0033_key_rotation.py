"""A new data key for a person, and their content sealed again under it (report 25, A-47).

`user_keys.superseded_at` is set on a key version when the next one is made: nothing new is
sealed under it after that.

Sealing rows again needs to change `content` in tables the app role may only add to (the
audit log, events, messages, fact versions), so it is not given to the app role. A role of
its own, `pa_sakha_rotator`, may read and change `content` in the sealed tables and nothing
else in them. The owner policies were created for every role, so they bind it as well: it
works inside `app.user_id`, one person at a time.

What it holds besides that is what a change to a fact, an entity or an item does by trigger,
with the rights of whoever made the change: the person's memory version, the version counter,
and dropping the pages that cite what changed. The index segment it may only delete; the
index is built again by the app (ADR 0026).

Revision ID: 0033
Revises: 0032
"""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

ROTATOR = "pa_sakha_rotator"
# Table -> the column its sealed content is bound to. Kept in step with
# `pa_sakha_core.db.sealed.SEALED` by a test; the index segment is not here, it is rebuilt.
SEALED = {
    "approvals": "id",
    "attachments": "id",
    "audit_log": "id",
    "calendar_events": "id",
    "connections": "id",
    "debug_captures": "id",
    "document_chunks": "id",
    "entities": "id",
    "events": "id",
    "facts": "id",
    "fact_versions": "fact_id",
    "items": "id",
    "messages": "id",
    "pages": "id",
    "questions": "id",
    "rituals": "id",
}


def upgrade() -> None:
    op.add_column("user_keys", sa.Column("superseded_at", sa.DateTime(timezone=True)))
    op.execute(
        f"""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROTATOR}') THEN
            CREATE ROLE {ROTATOR} NOLOGIN NOSUPERUSER NOBYPASSRLS;
          END IF;
        END $$
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {ROTATOR}")
    op.execute(f"GRANT SELECT, INSERT ON user_keys TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (superseded_at) ON user_keys TO {ROTATOR}")
    for table, row_id in SEALED.items():
        op.execute(f"GRANT SELECT (user_id, {row_id}, content) ON {table} TO {ROTATOR}")
        op.execute(f"GRANT UPDATE (content) ON {table} TO {ROTATOR}")
    # An uploaded file's bytes are in the blob store; its row names them by their hash.
    op.execute(f"GRANT SELECT (blob_sha256), UPDATE (blob_sha256) ON attachments TO {ROTATOR}")
    # The person's row lock, and what the triggers on facts, entities and items do.
    op.execute(f"GRANT SELECT (id) ON users TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (memory_version) ON users TO {ROTATOR}")
    op.execute(f"GRANT USAGE ON SEQUENCE memory_versions TO {ROTATOR}")
    op.execute(f"GRANT SELECT (kind, anchor, cites) ON pages TO {ROTATOR}")
    op.execute(f"GRANT DELETE ON pages TO {ROTATOR}")
    op.execute(f"GRANT SELECT (user_id, content), DELETE ON memory_index_segments TO {ROTATOR}")


def downgrade() -> None:
    for table in (*SEALED, "users", "user_keys", "memory_index_segments"):
        op.execute(f"REVOKE ALL ON {table} FROM {ROTATOR}")
    op.execute(f"REVOKE USAGE ON SEQUENCE memory_versions FROM {ROTATOR}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {ROTATOR}")
    op.drop_column("user_keys", "superseded_at")
