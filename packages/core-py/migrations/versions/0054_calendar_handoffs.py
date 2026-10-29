"""Short-lived, one-use phone to browser Calendar handoffs.

Revision ID: 0054
Revises: 0053
"""

import sqlalchemy as sa
from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calendar_handoffs",
        sa.Column("code_hash", sa.Text(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_calendar_handoffs_user_id", "calendar_handoffs", ["user_id"])
    op.create_index("ix_calendar_handoffs_expires_at", "calendar_handoffs", ["expires_at"])
    op.execute("ALTER TABLE calendar_handoffs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE calendar_handoffs FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY calendar_handoffs_owner ON calendar_handoffs "
        "USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)"
    )
    owner = op.get_bind().scalar(sa.text("SELECT current_user"))
    quoted_owner = op.get_bind().dialect.identifier_preparer.quote(owner)
    op.execute(
        "CREATE POLICY calendar_handoffs_consumer ON calendar_handoffs "
        f"FOR DELETE TO {quoted_owner} USING (true)"
    )
    op.execute(
        "CREATE POLICY calendar_handoffs_reader ON calendar_handoffs "
        f"FOR SELECT TO {quoted_owner} USING (true)"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON calendar_handoffs TO pa_sakha_app")
    op.execute(
        """
        CREATE FUNCTION consume_calendar_handoff(digest text) RETURNS uuid
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.calendar_handoffs WHERE code_hash = digest
            RETURNING user_id, expires_at)
          SELECT CASE WHEN expires_at > now() THEN user_id END FROM gone
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION consume_calendar_handoff(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION consume_calendar_handoff(text) TO pa_sakha_app")
    op.execute(
        """
        CREATE FUNCTION purge_calendar_handoffs() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.calendar_handoffs WHERE expires_at <= now() RETURNING 1)
          SELECT count(*)::integer FROM gone
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION purge_calendar_handoffs() FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION purge_calendar_handoffs() TO pa_sakha_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION consume_calendar_handoff(text)")
    op.execute("DROP FUNCTION purge_calendar_handoffs()")
    op.drop_table("calendar_handoffs")
