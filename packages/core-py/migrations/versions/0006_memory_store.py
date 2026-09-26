"""Curated memory: entities, facts, fact_versions (#30, ADR 0006, ADR 0021).

Meaning-bearing fields are sealed in `content` under the user's key; the plaintext columns are
operational only, so no database query can search memory content (ADR 0021). Row-level
security is enabled and forced on all three tables (ADR 0017).

Revision ID: 0006
Revises: 0005
"""

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
KINDS = ("biographical", "stated_pref", "revealed_pref", "belief", "relationship", "routine",
         "boundary", "rule", "goal_context", "world")  # fmt: skip
STATUSES = ("active", "pending", "conflict", "superseded")
TRUST = ("user_direct", "user_confirmed", "inferred", "connector", "external")


def _in(column: str, values: tuple[str, ...], name: str | None = None) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")", name=name or column
    )


def _user() -> sa.Column[UUID]:
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def _ts(name: str) -> sa.Column[datetime]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "entities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        _in("type", ("person", "place", "organization", "project", "thing")),
    )
    op.create_index("ix_entities_user_id", "entities", ["user_id"])
    op.create_table(
        "facts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _user(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("trust", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("scope", sa.Text(), server_default="global", nullable=False),
        sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
        sa.Column(
            "subject_entity_id", sa.Uuid(), sa.ForeignKey("entities.id", ondelete="SET NULL")
        ),
        sa.Column("object_entity_id", sa.Uuid(), sa.ForeignKey("entities.id", ondelete="SET NULL")),
        sa.Column("valid_from", sa.DateTime(timezone=True)),
        sa.Column("valid_to", sa.DateTime(timezone=True)),
        sa.Column("superseded_by", sa.Uuid(), sa.ForeignKey("facts.id", ondelete="SET NULL")),
        sa.Column(
            "evidence_event_ids", ARRAY(sa.Uuid()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("use_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        _ts("recorded_at"),
        _ts("updated_at"),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _in("kind", KINDS),
        _in("status", STATUSES),
        _in("scope", ("global", "domain", "project")),
        _in("trust", TRUST, "trust_level"),
        sa.CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence"),
    )
    op.create_index("ix_facts_user_id_status", "facts", ["user_id", "status"])
    op.create_table(
        "fact_versions",
        sa.Column(
            "fact_id", sa.Uuid(), sa.ForeignKey("facts.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        _user(),
        sa.Column("actor", sa.Text(), nullable=False),
        sa.Column("change", sa.Text(), nullable=False),
        _ts("created_at"),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _in("actor", ("user", "extractor", "consolidator", "system")),
    )
    op.create_index("ix_fact_versions_user_id", "fact_versions", ["user_id"])

    grants = {
        "entities": "SELECT, INSERT, DELETE",
        "facts": "SELECT, INSERT, DELETE",
        "fact_versions": "SELECT, INSERT, DELETE",
    }
    for table, privileges in grants.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (user_id = {CURRENT_USER})")
        op.execute(f"GRANT {privileges} ON {table} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (content, updated_at) ON entities TO {APP_ROLE}")
    op.execute(
        "GRANT UPDATE (status, trust, confidence, valid_to, superseded_by, evidence_event_ids,"
        f" version, use_count, last_used_at, updated_at, content) ON facts TO {APP_ROLE}"
    )


def downgrade() -> None:
    op.drop_table("fact_versions")
    op.drop_table("facts")
    op.drop_table("entities")
