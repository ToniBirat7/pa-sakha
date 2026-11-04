"""Sentences waiting to be streamed, in Postgres so any API task can stream them (B3).

Revision ID: 0060
Revises: 0059
"""

import sqlalchemy as sa
from alembic import op

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "speech_tickets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("code_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_speech_tickets_user_id", "speech_tickets", ["user_id"])
    op.create_index("ix_speech_tickets_expires_at", "speech_tickets", ["expires_at"])
    op.execute("ALTER TABLE speech_tickets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE speech_tickets FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY speech_tickets_owner ON speech_tickets "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    owner = op.get_bind().scalar(sa.text("SELECT current_user"))
    quoted_owner = op.get_bind().dialect.identifier_preparer.quote(owner)
    # The daily purge runs as the owner, which on RDS cannot bypass row security.
    op.execute(
        f"CREATE POLICY speech_tickets_purger ON speech_tickets FOR DELETE TO {quoted_owner} "
        "USING (true)"
    )
    op.execute(
        f"CREATE POLICY speech_tickets_reader ON speech_tickets FOR SELECT TO {quoted_owner} "
        "USING (true)"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON speech_tickets TO pa_sakha_app")
    op.execute("GRANT SELECT (id, user_id, content) ON speech_tickets TO pa_sakha_rotator")
    op.execute("GRANT UPDATE (content) ON speech_tickets TO pa_sakha_rotator")
    op.execute(
        """
        CREATE FUNCTION purge_speech_tickets() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.speech_tickets WHERE expires_at <= now() RETURNING 1)
          SELECT count(*)::integer FROM gone
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION purge_speech_tickets() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION purge_speech_tickets() TO pa_sakha_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION purge_speech_tickets()")
    op.drop_table("speech_tickets")
