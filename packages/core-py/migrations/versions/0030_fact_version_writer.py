"""Which registry and prompt wrote a fact version (ADR 0030, report 19 section 5.4).

A fact version recorded who changed the fact (user, extractor, consolidator, system) and
why, but not which models or instructions were in force. After a bad prompt or a bad model
that is what tells the versions to look at from the rest. Both are empty for a change a
person made by hand, and for every version written before this.

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fact_versions", sa.Column("registry_version", sa.Integer(), nullable=True))
    op.add_column("fact_versions", sa.Column("prompt", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("fact_versions", "prompt")
    op.drop_column("fact_versions", "registry_version")
