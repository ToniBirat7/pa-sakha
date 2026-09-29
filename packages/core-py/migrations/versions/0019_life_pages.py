"""Life pages (ADR 0024, #114): vision.md and one page per goal, compiled from the goal
hierarchy the way core.md is compiled from facts.

`pages.goal_id` anchors a goal's page to its item (deleting the goal deletes the page), and
one page per kind, entity and goal is the rule. Any change to a life item, or to an item
under one, drops the user's vision and goal pages; reads recompile what is missing.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

KINDS_BEFORE = ("core", "style", "routines", "entity", "index")
KINDS = (*KINDS_BEFORE, "vision", "goal")
LIFE = "('vision', 'value', 'goal', 'project', 'milestone', 'routine')"


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.drop_constraint("kind", "pages", type_="check")
    op.create_check_constraint("kind", "pages", _in("kind", KINDS))
    op.add_column(
        "pages",
        sa.Column("goal_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="CASCADE")),
    )
    op.drop_constraint("uq_pages_one_per_anchor", "pages", type_="unique")
    op.create_unique_constraint(
        "uq_pages_one_per_anchor",
        "pages",
        ["user_id", "kind", "anchor", "goal_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.execute(
        f"""
        CREATE FUNCTION drop_life_pages() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
          row_ public.items := COALESCE(NEW, OLD);
        BEGIN
          IF row_.kind IN {LIFE} OR row_.parent_id IS NOT NULL
             OR (TG_OP = 'UPDATE' AND OLD.parent_id IS NOT NULL) THEN
            DELETE FROM public.pages
            WHERE user_id = row_.user_id AND kind IN ('vision', 'goal');
          END IF;
          RETURN NULL;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER items_drop_life_pages AFTER INSERT OR UPDATE OR DELETE ON items
        FOR EACH ROW EXECUTE FUNCTION drop_life_pages()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER items_drop_life_pages ON items")
    op.execute("DROP FUNCTION drop_life_pages()")
    op.execute("DELETE FROM pages WHERE kind IN ('vision', 'goal')")
    op.drop_constraint("uq_pages_one_per_anchor", "pages", type_="unique")
    op.create_unique_constraint(
        "uq_pages_one_per_anchor",
        "pages",
        ["user_id", "kind", "anchor"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_column("pages", "goal_id")
    op.drop_constraint("kind", "pages", type_="check")
    op.create_check_constraint("kind", "pages", _in("kind", KINDS_BEFORE))
