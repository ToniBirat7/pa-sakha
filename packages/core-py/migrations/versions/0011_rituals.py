"""Rituals and nudges (#29): user settings, one ritual per kind per local day, reminders.

`ritual_roster()` and `due_reminders()` are SECURITY DEFINER lookups for the sweep; they
return ids, time zones and times only, never content. The unique constraints are what make
a ritual or a reminder impossible to send twice, whatever the scheduler does.

Revision ID: 0011
Revises: 0010
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def _user(primary_key: bool = False) -> sa.Column[UUID]:
    return sa.Column(
        "user_id",
        sa.Uuid(),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        primary_key=primary_key,
    )


def _ts(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.add_column("messages", sa.Column("kind", sa.Text(), server_default="chat", nullable=False))
    op.create_table(
        "user_settings",
        _user(primary_key=True),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("morning_at", sa.Time(), server_default="07:30", nullable=False),
        sa.Column("evening_at", sa.Time(), server_default="21:00", nullable=False),
        sa.Column("weekly_day", sa.Integer(), server_default="6", nullable=False),
        sa.Column("rituals_on", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("quiet_start", sa.Time(), server_default="22:00", nullable=False),
        sa.Column("quiet_end", sa.Time(), server_default="07:00", nullable=False),
        sa.Column("nudge_budget", sa.Integer(), server_default="3", nullable=False),
        sa.Column("muted", ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        _ts("updated_at"),
        sa.CheckConstraint("weekly_day BETWEEN 0 AND 6", name="weekly_day"),
        sa.CheckConstraint("nudge_budget BETWEEN 0 AND 10", name="nudge_budget"),
    )
    op.create_table(
        "rituals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("local_day", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), server_default="sent", nullable=False),
        _ts("created_at"),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("kind IN ('morning', 'evening', 'weekly')", name="kind"),
        sa.CheckConstraint("status IN ('sent', 'accepted')", name="status"),
        sa.UniqueConstraint("user_id", "kind", "local_day", name="uq_rituals_once_a_day"),
    )
    op.create_table(
        "nudges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("local_day", sa.Date(), nullable=False),
        _ts("sent_at"),
        sa.Column("outcome", sa.Text(), server_default="sent", nullable=False),
        sa.UniqueConstraint("item_id", "kind", "due_at", name="uq_nudges_once_per_due_time"),
    )
    op.create_index("ix_nudges_user_id", "nudges", ["user_id"])

    grants = {
        "user_settings": "SELECT, INSERT, DELETE",
        "rituals": "SELECT, INSERT, DELETE",
        "nudges": "SELECT, INSERT, DELETE",
    }
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (timezone, morning_at, evening_at, weekly_day, rituals_on, quiet_start,"
        f" quiet_end, nudge_budget, muted, updated_at) ON user_settings TO {APP_ROLE}"
    )
    op.execute(f"GRANT UPDATE (status) ON rituals TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (outcome) ON nudges TO {APP_ROLE}")
    op.execute(
        f"""
        CREATE FUNCTION ritual_roster()
        RETURNS TABLE (user_id uuid, timezone text, morning_at time, evening_at time,
                       weekly_day integer)
        {DEFINER} AS $$
          SELECT s.user_id, s.timezone, s.morning_at, s.evening_at, s.weekly_day
          FROM public.user_settings s WHERE s.rituals_on
        $$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION due_reminders()
        RETURNS TABLE (user_id uuid, item_id uuid, remind_at timestamptz, timezone text)
        {DEFINER} AS $$
          SELECT i.user_id, i.id, i.remind_at, s.timezone
          FROM public.items i
          JOIN public.user_settings s ON s.user_id = i.user_id
          WHERE i.status = 'open' AND i.remind_at <= now()
            AND NOT EXISTS (
              SELECT 1 FROM public.nudges n
              WHERE n.item_id = i.id AND n.kind = 'reminder' AND n.due_at = i.remind_at)
        $$
        """
    )
    for function in ("ritual_roster()", "due_reminders()"):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION due_reminders()")
    op.execute("DROP FUNCTION ritual_roster()")
    op.drop_table("nudges")
    op.drop_table("rituals")
    op.drop_table("user_settings")
    op.drop_column("messages", "kind")
