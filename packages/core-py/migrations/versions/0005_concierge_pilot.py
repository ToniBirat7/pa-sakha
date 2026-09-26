"""Concierge pilot tables (#23, docs/legal/pilot-consent.md).

User-scoped tables follow ADR 0017: row-level security enabled and forced, owner policy, grants.
The scheduler must find every participant due a prompt before any user context exists, so
`pilot_roster()` is a SECURITY DEFINER function returning only what scheduling needs, and
`pilot_retention()` returns only aggregate counts. `pilot_crisis_daily` holds no user data.

Revision ID: 0005
Revises: 0004
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def _user_fk() -> sa.ForeignKey:
    return sa.ForeignKey("users.id", ondelete="CASCADE")


def _now() -> sa.Column[datetime]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "pilot_participants",
        sa.Column("user_id", sa.Uuid(), _user_fk(), primary_key=True),
        sa.Column("consent_step", sa.Integer(), server_default="0", nullable=False),
        sa.Column("country", sa.Text()),
        sa.Column("timezone", sa.Text()),
        sa.Column("paused", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column("last_disclosure_at", sa.DateTime(timezone=True)),
        _now(),
    )
    op.create_table(
        "pilot_rituals",
        sa.Column("user_id", sa.Uuid(), _user_fk(), primary_key=True),
        sa.Column("local_day", sa.Date(), primary_key=True),
        sa.Column("ritual", sa.Text(), primary_key=True),
        sa.Column(
            "sent_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("replied_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("ritual IN ('morning', 'evening')", name="ritual"),
    )
    op.create_table(
        "pilot_access_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), _user_fk(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
    )
    op.create_index("ix_pilot_access_log_user_id", "pilot_access_log", ["user_id"])
    grants = {
        "pilot_participants": "SELECT, INSERT, UPDATE, DELETE",
        "pilot_rituals": "SELECT, INSERT, DELETE",
        "pilot_access_log": "SELECT, INSERT",
    }
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (replied_at) ON pilot_rituals TO {APP_ROLE}")

    op.create_table(
        "pilot_crisis_daily",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("activations", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE (activations) ON pilot_crisis_daily TO {APP_ROLE}")

    op.execute(
        f"""
        CREATE FUNCTION pilot_roster()
        RETURNS TABLE (user_id uuid, telegram_id text, timezone text, active boolean)
        {DEFINER} AS $$
          SELECT p.user_id, i.subject, p.timezone,
                 p.consent_step = 4 AND NOT p.paused AND p.timezone IS NOT NULL
          FROM public.pilot_participants p
          JOIN public.identities i ON i.user_id = p.user_id AND i.provider = 'telegram'
        $$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION pilot_retention()
        RETURNS TABLE (week integer, ritual text, sent bigint, replied bigint)
        {DEFINER} AS $$
          SELECT ((r.local_day - p.created_at::date) / 7 + 1)::integer AS week, r.ritual,
                 count(*), count(r.replied_at)
          FROM public.pilot_rituals r
          JOIN public.pilot_participants p ON p.user_id = r.user_id
          GROUP BY 1, 2 ORDER BY 1, 2
        $$
        """
    )
    for function in ("pilot_roster()", "pilot_retention()"):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION pilot_retention()")
    op.execute("DROP FUNCTION pilot_roster()")
    op.drop_table("pilot_crisis_daily")
    op.drop_table("pilot_access_log")
    op.drop_table("pilot_rituals")
    op.drop_table("pilot_participants")
