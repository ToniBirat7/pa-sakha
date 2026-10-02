"""Which instructions a model call ran under (report 19 section 6, row 21).

The ledger recorded the registry version of every billed request and nothing about the
prompt, so a change in quality or cost could not be tied to a change of instructions. The new
column is a short hash of the instructions, the same one a fact version carries (migration
0030); no content. Empty for calls recorded before this.

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("model_calls", sa.Column("prompt", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("model_calls", "prompt")
