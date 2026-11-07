"""One compiled page per life area (report 53 section 5, step 2.4 of the evening replan):
pages of kind `area`, one per area name, read whole by the `read_page` tool.

`pages.area` names the area a page is about, and one page per kind, entity, goal and area is
the rule. A change to a fact drops the pages citing it, as for every page.

Revision ID: 0073
Revises: 0072
"""

import sqlalchemy as sa
from alembic import op

revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None

KINDS_BEFORE = ("core", "style", "routines", "entity", "index", "vision", "goal")
KINDS = (*KINDS_BEFORE, "area")
AREAS = ("work", "learning", "home", "relationships", "community", "interests", "other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.drop_constraint("kind", "pages", type_="check")
    op.create_check_constraint("kind", "pages", _in("kind", KINDS))
    op.add_column("pages", sa.Column("area", sa.Text()))
    op.create_check_constraint("area", "pages", _in("area", AREAS))
    op.drop_constraint("uq_pages_one_per_anchor", "pages", type_="unique")
    op.create_unique_constraint(
        "uq_pages_one_per_anchor",
        "pages",
        ["user_id", "kind", "anchor", "goal_id", "area"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.execute("DELETE FROM pages WHERE kind = 'area'")
    op.drop_constraint("uq_pages_one_per_anchor", "pages", type_="unique")
    op.create_unique_constraint(
        "uq_pages_one_per_anchor",
        "pages",
        ["user_id", "kind", "anchor", "goal_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint("area", "pages", type_="check")
    op.drop_column("pages", "area")
    op.drop_constraint("kind", "pages", type_="check")
    op.create_check_constraint("kind", "pages", _in("kind", KINDS_BEFORE))
