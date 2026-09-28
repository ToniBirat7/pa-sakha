"""Connectors (#33, ADR 0012): the token vault and the Google Calendar event cache.

Tokens (refresh, sync and push-channel) are sealed with the user's key, so crypto-shred takes
them too. `calendar_roster()` gives the sync sweep ids, statuses and times only, and
`calendar_channel_owner()` maps a push channel id to its user so the webhook can check the
channel's sealed token under that user's row-level security.

Revision ID: 0016
Revises: 0015
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def _user() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def _at(name: str, *, now: bool = False) -> sa.Column[datetime]:
    if now:
        return sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        )
    return sa.Column(name, sa.DateTime(timezone=True))


def upgrade() -> None:
    op.create_table(
        "connections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("channel_id", sa.Text()),
        sa.Column("channel_resource_id", sa.Text()),
        _at("channel_expires_at"),
        _at("synced_at"),
        _at("created_at", now=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'broken')", name="status"),
        sa.CheckConstraint("provider IN ('google_calendar')", name="provider"),
        sa.UniqueConstraint("user_id", "provider", name="uq_connections_one_per_provider"),
        sa.UniqueConstraint("channel_id", name="uq_connections_channel_id"),
    )
    op.create_table(
        "calendar_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column(
            "connection_id",
            sa.Uuid(),
            sa.ForeignKey("connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("all_day", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("connection_id", "external_id", name="uq_calendar_events_external"),
    )
    op.create_index(
        "ix_calendar_events_user_id_start_at", "calendar_events", ["user_id", "start_at"]
    )
    for table in ("connections", "calendar_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT SELECT, INSERT, DELETE ON {table} TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (status, channel_id, channel_resource_id, channel_expires_at, synced_at,"
        f" content) ON connections TO {APP_ROLE}"
    )
    op.execute(
        f"GRANT UPDATE (start_at, end_at, all_day, content) ON calendar_events TO {APP_ROLE}"
    )
    op.execute(
        f"""
        CREATE FUNCTION calendar_roster()
        RETURNS TABLE (user_id uuid, connection_id uuid, status text,
                       channel_expires_at timestamptz, synced_at timestamptz)
        {DEFINER} AS $$
          SELECT c.user_id, c.id, c.status, c.channel_expires_at, c.synced_at
          FROM public.connections c WHERE c.provider = 'google_calendar'
        $$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION calendar_channel_owner(channel text)
        RETURNS TABLE (user_id uuid, connection_id uuid)
        {DEFINER} AS $$
          SELECT c.user_id, c.id FROM public.connections c WHERE c.channel_id = channel
        $$
        """
    )
    for function in ("calendar_roster()", "calendar_channel_owner(text)"):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION calendar_channel_owner(text)")
    op.execute("DROP FUNCTION calendar_roster()")
    op.drop_table("calendar_events")
    op.drop_table("connections")
