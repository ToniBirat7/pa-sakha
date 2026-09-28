"""Reporting (#48, #71): ritual completion, a read-only reporting role, and spend that
outlives accounts.

`pa_sakha_reporting` reads across users, but only metadata columns (ids, kinds, statuses,
times, counts and costs), never a sealed `content` column; the KPI report runs as it.
`usage_daily_global` holds spend with no user in it: `delete_account` rolls a user's ledger
into it before the rows go, and `retire_old_ledger()` does the same for ledger rows older than
13 months, so margin history survives both.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
REPORTING = "pa_sakha_reporting"
# Metadata the reports may read, per table; content stays sealed and out of reach.
READABLE = {
    "users": "id, created_at, adult_confirmed_at, restricted_at",
    "user_settings": "user_id, timezone, rituals_on, onboarded_at",
    "rituals": "user_id, kind, local_day, status, created_at, completed_at",
    "messages": "user_id, role, kind, created_at, crisis",
    "events": "user_id, occurred_at, source",
    "nudges": "user_id, kind, outcome, sent_at, local_day",
    "fact_versions": "user_id, actor, change, created_at",
    "model_calls": "user_id, at, tier, endpoint, input_tokens, output_tokens, cost_usd",
}


def upgrade() -> None:
    op.add_column("rituals", sa.Column("completed_at", sa.DateTime(timezone=True)))
    op.execute(f"GRANT UPDATE (completed_at) ON rituals TO {APP_ROLE}")
    op.create_table(
        "usage_daily_global",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("tier", sa.Text(), primary_key=True),
        sa.Column("endpoint", sa.Text(), primary_key=True),
        sa.Column("calls", sa.Integer(), server_default="0", nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("cost_usd", sa.Numeric(14, 8), server_default="0", nullable=False),
    )
    op.execute(f"GRANT SELECT, INSERT ON usage_daily_global TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (calls, input_tokens, output_tokens, cost_usd) ON usage_daily_global "
        f"TO {APP_ROLE}"
    )
    op.execute(
        f"""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{REPORTING}') THEN
            CREATE ROLE {REPORTING} NOLOGIN NOSUPERUSER NOBYPASSRLS;
          END IF;
        END $$
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {REPORTING}")
    op.execute(f"GRANT SELECT ON usage_daily_global TO {REPORTING}")
    for table, columns in READABLE.items():
        op.execute(f"GRANT SELECT ({columns}) ON {table} TO {REPORTING}")
        op.execute(
            f"CREATE POLICY {table}_reporting ON {table} FOR SELECT TO {REPORTING} USING (true)"
        )
    op.execute(
        """
        CREATE FUNCTION retire_old_ledger() RETURNS integer
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH old AS (
            DELETE FROM public.model_calls WHERE at < now() - interval '13 months'
            RETURNING at, tier, endpoint, input_tokens, output_tokens, cost_usd),
          rolled AS (
            INSERT INTO public.usage_daily_global AS g
              (day, tier, endpoint, calls, input_tokens, output_tokens, cost_usd)
            SELECT (at AT TIME ZONE 'UTC')::date, tier, endpoint, count(*), sum(input_tokens),
                   sum(output_tokens), sum(cost_usd)
            FROM old GROUP BY 1, 2, 3
            ON CONFLICT (day, tier, endpoint) DO UPDATE SET
              calls = g.calls + excluded.calls,
              input_tokens = g.input_tokens + excluded.input_tokens,
              output_tokens = g.output_tokens + excluded.output_tokens,
              cost_usd = g.cost_usd + excluded.cost_usd
            RETURNING 1),
          spend AS (
            DELETE FROM public.user_daily_spend WHERE day < (now() - interval '13 months')::date)
          -- Data-modifying parts of a WITH run once whether or not they are read.
          SELECT count(*)::integer FROM old
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION retire_old_ledger() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION retire_old_ledger() TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION retire_old_ledger()")
    for table, columns in READABLE.items():
        op.execute(f"DROP POLICY {table}_reporting ON {table}")
        op.execute(f"REVOKE SELECT ({columns}) ON {table} FROM {REPORTING}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {REPORTING}")
    op.drop_table("usage_daily_global")
    op.drop_column("rituals", "completed_at")
