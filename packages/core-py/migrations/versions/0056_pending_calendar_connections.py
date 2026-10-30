"""Hold a hand-off's sealed Google token until its issuing phone finishes.

Revision ID: 0056
Revises: 0055
"""

import sqlalchemy as sa
from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pending_calendar_connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.create_index(
        "ix_pending_calendar_connections_user_id", "pending_calendar_connections", ["user_id"]
    )
    op.create_index(
        "ix_pending_calendar_connections_expires_at", "pending_calendar_connections", ["expires_at"]
    )
    op.execute("ALTER TABLE pending_calendar_connections ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE pending_calendar_connections FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY pending_calendar_connections_owner ON pending_calendar_connections "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    owner = op.get_bind().scalar(sa.text("SELECT current_user"))
    quoted_owner = op.get_bind().dialect.identifier_preparer.quote(owner)
    op.execute(
        "CREATE POLICY pending_calendar_connections_consumer ON pending_calendar_connections "
        f"FOR DELETE TO {quoted_owner} USING (true)"
    )
    op.execute(
        "CREATE POLICY pending_calendar_connections_reader ON pending_calendar_connections "
        f"FOR SELECT TO {quoted_owner} USING (true)"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON pending_calendar_connections TO pa_sakha_app")
    op.execute(
        "GRANT SELECT (id, user_id, content) ON pending_calendar_connections TO pa_sakha_rotator"
    )
    op.execute("GRANT UPDATE (content) ON pending_calendar_connections TO pa_sakha_rotator")
    op.execute(
        """
        CREATE FUNCTION consume_pending_calendar_connection(digest text)
        RETURNS TABLE(id uuid, content bytea)
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.pending_calendar_connections WHERE code_hash = digest
            RETURNING pending_calendar_connections.id,
              pending_calendar_connections.user_id,
              pending_calendar_connections.content,
              pending_calendar_connections.expires_at)
          SELECT gone.id, gone.content FROM gone
          WHERE gone.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
            AND gone.expires_at > now()
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION consume_pending_calendar_connection(text) FROM PUBLIC")
    op.execute(
        "GRANT EXECUTE ON FUNCTION consume_pending_calendar_connection(text) TO pa_sakha_app"
    )
    op.execute(
        """
        CREATE FUNCTION purge_pending_calendar_connections() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.pending_calendar_connections WHERE expires_at <= now()
            RETURNING 1)
          SELECT count(*)::integer FROM gone
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION purge_pending_calendar_connections() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION purge_pending_calendar_connections() TO pa_sakha_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION consume_pending_calendar_connection(text)")
    op.execute("DROP FUNCTION purge_pending_calendar_connections()")
    op.drop_table("pending_calendar_connections")
