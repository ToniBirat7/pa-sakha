"""Reports of one chat reply, with sealed notes and recorded operator reads.

Revision ID: 0054
Revises: 0053
"""

import sqlalchemy as sa
from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"
REPORTING = "pa_sakha_reporting"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "reply_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "message_id",
            sa.Uuid(),
            sa.ForeignKey("messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("reason IN ('offensive', 'wrong', 'unsafe', 'other')", name="reason"),
    )
    op.create_index("ix_reply_reports_user_id", "reply_reports", ["user_id"])
    op.create_index("ix_reply_reports_message_id", "reply_reports", ["message_id"], unique=True)
    op.execute("ALTER TABLE reply_reports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE reply_reports FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY reply_reports_owner ON reply_reports USING (user_id = {CURRENT_USER})"
    )
    op.execute(f"GRANT SELECT, INSERT, DELETE ON reply_reports TO {APP_ROLE}")
    op.execute(f"GRANT SELECT (user_id, id, content) ON reply_reports TO {ROTATOR}")
    op.execute(f"GRANT UPDATE (content) ON reply_reports TO {ROTATOR}")
    op.execute(f"GRANT SELECT (reason) ON reply_reports TO {REPORTING}")
    op.execute(
        f"CREATE POLICY reply_reports_reporting ON reply_reports FOR SELECT TO {REPORTING} "
        "USING (true)"
    )
    op.add_column(
        "debug_reads",
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("reply_reports.id", ondelete="SET NULL")),
    )
    op.add_column(
        "debug_reads", sa.Column("kind", sa.Text(), server_default="capture", nullable=False)
    )
    op.create_check_constraint("kind", "debug_reads", "kind IN ('capture', 'report')")
    op.create_index("ix_debug_reads_report_id", "debug_reads", ["report_id"])
    op.execute(f"GRANT SELECT, INSERT ON debug_reads TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (report_id) ON debug_reads TO {APP_ROLE}")
    op.execute(
        """
        CREATE FUNCTION reply_report_owner(report uuid) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT r.user_id FROM public.reply_reports r WHERE r.id = report
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION reply_report_owner(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION reply_report_owner(uuid) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION reply_report_owner(uuid)")
    op.drop_column("debug_reads", "report_id")
    op.drop_column("debug_reads", "kind")
    op.drop_table("reply_reports")
