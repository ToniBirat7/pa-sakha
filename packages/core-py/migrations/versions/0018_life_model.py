"""The life model (ADR 0024, #114): a goal hierarchy in items, and when Sakha stopped
believing a fact.

`items` gains `parent_id`, `target_at`, `recurrence` (an RRULE, checked in code) and
`progress` (0 to 100), and the kinds vision, value, goal, project, milestone and routine.
Titles and reasons stay sealed in `content`; kind, parent, dates and progress are plaintext
structure. A trigger keeps a parent the same user's item and refuses a cycle; deleting a
parent leaves its children at the top.

`facts.retired_at` is system time's end: a trigger stamps it when a fact is superseded and
clears it if the fact is believed again, so no write path can forget it. Superseded facts
already stored take their `updated_at`. The app role cannot write it.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
KINDS_BEFORE = ("task", "commitment", "note")
KINDS = (*KINDS_BEFORE, "vision", "value", "goal", "project", "milestone", "routine")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.drop_constraint("kind", "items", type_="check")
    op.create_check_constraint("kind", "items", _in("kind", KINDS))
    op.add_column(
        "items",
        sa.Column("parent_id", sa.Uuid(), sa.ForeignKey("items.id", ondelete="SET NULL")),
    )
    op.add_column("items", sa.Column("target_at", sa.DateTime(timezone=True)))
    op.add_column("items", sa.Column("recurrence", sa.Text()))
    op.add_column("items", sa.Column("progress", sa.SmallInteger()))
    op.create_check_constraint(
        "progress", "items", "progress IS NULL OR (progress >= 0 AND progress <= 100)"
    )
    op.create_index("ix_items_parent_id", "items", ["parent_id"])
    op.execute(f"GRANT UPDATE (parent_id, target_at, recurrence, progress) ON items TO {APP_ROLE}")
    # Invoker rights: under row-level security another user's item is invisible, and the
    # explicit user check covers roles that bypass it.
    op.execute(
        """
        CREATE FUNCTION check_item_parent() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.parent_id IS NULL THEN
            RETURN NEW;
          END IF;
          IF NOT EXISTS (
            SELECT 1 FROM public.items WHERE id = NEW.parent_id AND user_id = NEW.user_id
          ) THEN
            RAISE EXCEPTION 'item parent % is not an item of the same user', NEW.parent_id
              USING ERRCODE = 'foreign_key_violation';
          END IF;
          IF EXISTS (
            WITH RECURSIVE up (id, parent_id) AS (
              SELECT id, parent_id FROM public.items WHERE id = NEW.parent_id
              UNION
              SELECT i.id, i.parent_id FROM public.items i JOIN up ON i.id = up.parent_id
            )
            SELECT 1 FROM up WHERE id = NEW.id
          ) THEN
            RAISE EXCEPTION 'item % would be its own ancestor', NEW.id
              USING ERRCODE = 'check_violation';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER items_check_parent BEFORE INSERT OR UPDATE OF parent_id ON items
        FOR EACH ROW EXECUTE FUNCTION check_item_parent()
        """
    )

    op.add_column("facts", sa.Column("retired_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE facts SET retired_at = updated_at WHERE status = 'superseded'")
    op.execute(
        """
        CREATE FUNCTION stamp_fact_retired() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.status = 'superseded' THEN
            NEW.retired_at := COALESCE(NEW.retired_at, now());
          ELSE
            NEW.retired_at := NULL;
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER facts_stamp_retired BEFORE INSERT OR UPDATE OF status ON facts
        FOR EACH ROW EXECUTE FUNCTION stamp_fact_retired()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER facts_stamp_retired ON facts")
    op.execute("DROP FUNCTION stamp_fact_retired()")
    op.drop_column("facts", "retired_at")
    op.execute("DROP TRIGGER items_check_parent ON items")
    op.execute("DROP FUNCTION check_item_parent()")
    op.drop_index("ix_items_parent_id", "items")
    op.drop_constraint("progress", "items", type_="check")
    for column in ("progress", "recurrence", "target_at", "parent_id"):
        op.drop_column("items", column)
    op.drop_constraint("kind", "items", type_="check")
    op.create_check_constraint("kind", "items", _in("kind", KINDS_BEFORE))
