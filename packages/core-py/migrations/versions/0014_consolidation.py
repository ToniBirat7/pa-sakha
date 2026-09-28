"""Consolidation (#31, ADR 0006): compiled memory pages and nightly runs.

A page is a rebuildable view of active facts. Its path and markdown are sealed; `cites` lists
the fact ids it was built from. The triggers drop every page that cites a fact the moment the
fact is deleted, retired or changed, and the pages of an entity whose name changes, whatever
code made the change: a forget or a correction never lingers in a compiled page. A missing page
is compiled again on the next read or night.

`consolidation_roster()` is a SECURITY DEFINER lookup for the nightly sweep: ids, time zones
and timestamps only, never content.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.create_table(
        "pages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("anchor", sa.Uuid(), sa.ForeignKey("entities.id", ondelete="CASCADE")),
        sa.Column("cites", ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "compiled_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("kind IN ('core', 'style', 'routines', 'entity', 'index')", name="kind"),
        sa.UniqueConstraint(
            "user_id",
            "kind",
            "anchor",
            name="uq_pages_one_per_anchor",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_table(
        "consolidation_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("local_day", sa.Date(), nullable=False),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        *[
            sa.Column(name, sa.Integer(), server_default="0", nullable=False)
            for name in (
                "pages_changed",
                "pages_removed",
                "lines_changed",
                "facts_expired",
                "conflicts",
                "orphans",
            )
        ],
        sa.UniqueConstraint("user_id", "local_day", name="uq_consolidation_once_a_day"),
    )
    grants = {"pages": "SELECT, INSERT, DELETE", "consolidation_runs": "SELECT, INSERT"}
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (cites, version, compiled_at, content) ON pages TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (finished_at, pages_changed, pages_removed, lines_changed, facts_expired,"
        f" conflicts, orphans) ON consolidation_runs TO {APP_ROLE}"
    )

    # Invoker rights: the caller already sees only its own facts, and so only its own pages.
    op.execute(
        """
        CREATE FUNCTION drop_pages_citing_fact() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          DELETE FROM public.pages WHERE user_id = OLD.user_id AND OLD.id = ANY(cites);
          RETURN NULL;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER facts_drop_pages_on_delete AFTER DELETE ON facts
        FOR EACH ROW EXECUTE FUNCTION drop_pages_citing_fact()
        """
    )
    op.execute(
        """
        CREATE TRIGGER facts_drop_pages_on_change AFTER UPDATE OF status, content, valid_to
        ON facts FOR EACH ROW
        WHEN (OLD.status IS DISTINCT FROM NEW.status OR OLD.content IS DISTINCT FROM NEW.content
              OR OLD.valid_to IS DISTINCT FROM NEW.valid_to)
        EXECUTE FUNCTION drop_pages_citing_fact()
        """
    )
    op.execute(
        """
        CREATE FUNCTION drop_pages_naming_entity() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          DELETE FROM public.pages
          WHERE user_id = OLD.user_id AND (anchor = OLD.id OR kind = 'index');
          RETURN NULL;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER entities_drop_pages_on_rename AFTER UPDATE OF content ON entities
        FOR EACH ROW WHEN (OLD.content IS DISTINCT FROM NEW.content)
        EXECUTE FUNCTION drop_pages_naming_entity()
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION consolidation_roster()
        RETURNS TABLE (user_id uuid, timezone text, last_activity timestamptz,
                       last_run_day date, last_run_at timestamptz)
        {DEFINER} AS $$
          SELECT s.user_id, s.timezone,
                 GREATEST(
                   (SELECT max(f.updated_at) FROM public.facts f WHERE f.user_id = s.user_id),
                   (SELECT max(e.occurred_at) FROM public.events e WHERE e.user_id = s.user_id)),
                 r.local_day, r.started_at
          FROM public.user_settings s
          LEFT JOIN LATERAL (
            SELECT c.local_day, c.started_at FROM public.consolidation_runs c
            WHERE c.user_id = s.user_id ORDER BY c.local_day DESC LIMIT 1) r ON true
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION consolidation_roster() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION consolidation_roster() TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION consolidation_roster()")
    op.execute("DROP TRIGGER entities_drop_pages_on_rename ON entities")
    op.execute("DROP FUNCTION drop_pages_naming_entity()")
    op.execute("DROP TRIGGER facts_drop_pages_on_change ON facts")
    op.execute("DROP TRIGGER facts_drop_pages_on_delete ON facts")
    op.execute("DROP FUNCTION drop_pages_citing_fact()")
    op.drop_table("consolidation_runs")
    op.drop_table("pages")
