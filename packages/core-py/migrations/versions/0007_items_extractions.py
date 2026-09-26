"""Brain dump results: items (tasks, reminders, commitments, notes) and extractions (#28).

Item text is sealed in `content`; `extractions` holds counts and a fixed reason code, never
content. Row-level security is enabled and forced on both tables (ADR 0017).

Revision ID: 0007
Revises: 0006
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def _in(column: str, values: tuple[str, ...]) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")", name=column
    )


def _user() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def _ts(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def _count(name: str) -> sa.Column[int]:
    return sa.Column(name, sa.Integer(), server_default="0", nullable=False)


def upgrade() -> None:
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="open", nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("all_day", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("remind_at", sa.DateTime(timezone=True)),
        sa.Column("direction", sa.Text()),
        sa.Column("person_entity_id", sa.Uuid(), sa.ForeignKey("entities.id", ondelete="SET NULL")),
        sa.Column("source_event_id", sa.Uuid(), sa.ForeignKey("events.id", ondelete="SET NULL")),
        _ts("created_at"),
        _ts("updated_at"),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _in("kind", ("task", "commitment", "note")),
        _in("status", ("open", "done", "dropped")),
        sa.CheckConstraint(
            "direction IS NULL OR direction IN ('i_owe', 'they_owe')", name="direction"
        ),
    )
    op.create_index("ix_items_user_id_status", "items", ["user_id", "status"])
    op.create_index("ix_items_source_event_id", "items", ["source_event_id"])
    op.create_table(
        "extractions",
        sa.Column(
            "event_id", sa.Uuid(), sa.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True
        ),
        _user(),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        _count("tasks"),
        _count("reminders"),
        _count("commitments"),
        _count("notes"),
        _count("facts"),
        _count("dropped"),
        _ts("finished_at"),
        _in("status", ("done", "held", "paused", "skipped", "failed")),
    )
    op.create_index("ix_extractions_user_id", "extractions", ["user_id"])

    for table in ("items", "extractions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT SELECT, INSERT, DELETE ON {table} TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (status, due_at, all_day, remind_at, direction, person_entity_id,"
        f" updated_at, content) ON items TO {APP_ROLE}"
    )


def downgrade() -> None:
    op.drop_table("extractions")
    op.drop_table("items")
