"""Consented debug capture (#70, ADR 0020): consents, sealed captures and break-glass reads.

`debug_capture_owner()` and `purge_debug_captures()` are SECURITY DEFINER: the first maps a
capture id to its user so an operator's read can run under that user's row-level security
and be recorded; the second deletes expired captures for every user and returns a count.
The app role can never update or delete a read record.

Revision ID: 0015
Revises: 0014
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def _user() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def _now(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "debug_consents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        _now("granted_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_debug_consents_user_id", "debug_consents", ["user_id"])
    op.create_table(
        "debug_captures",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column(
            "consent_id",
            sa.Uuid(),
            sa.ForeignKey("debug_consents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tier", sa.Text(), nullable=False),
        _now("created_at"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_debug_captures_user_id", "debug_captures", ["user_id"])
    op.create_table(
        "debug_reads",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("capture_id", sa.Uuid(), sa.ForeignKey("debug_captures.id", ondelete="SET NULL")),
        sa.Column("operator", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        _now("read_at"),
    )
    op.create_index("ix_debug_reads_user_id", "debug_reads", ["user_id"])
    grants = {
        "debug_consents": "SELECT, INSERT",
        "debug_captures": "SELECT, INSERT, DELETE",
        "debug_reads": "SELECT, INSERT",
    }
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (revoked_at) ON debug_consents TO {APP_ROLE}")
    # SET NULL on a deleted capture is the one change a read record may undergo.
    op.execute(f"GRANT UPDATE (capture_id) ON debug_reads TO {APP_ROLE}")
    op.execute(
        """
        CREATE FUNCTION debug_capture_owner(capture uuid) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT c.user_id FROM public.debug_captures c WHERE c.id = capture
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION purge_debug_captures() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH gone AS (
            DELETE FROM public.debug_captures WHERE expires_at <= now() RETURNING 1)
          SELECT count(*)::integer FROM gone
        $$
        """
    )
    for function in ("debug_capture_owner(uuid)", "purge_debug_captures()"):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION purge_debug_captures()")
    op.execute("DROP FUNCTION debug_capture_owner(uuid)")
    op.drop_table("debug_reads")
    op.drop_table("debug_captures")
    op.drop_table("debug_consents")
