"""The life area a question is about, when code raised it (ADR 0029 rung 1, #123).

A question Sakha raises about a part of life nobody has spoken of carries that area's name in
the clear, so the next morning can tell which areas were already asked about without opening
every question the person ever got. Only an area's name from a fixed list is stored, never a
word of the question, and never health, money or faith, which are not asked about this way.
A question the model asks in a turn leaves it empty.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("area", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("questions", "area")
