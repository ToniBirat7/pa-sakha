"""Which process took a chat message, so one left by a dead process is answered at once.

A message whose turn was cut off by its process dying was answered by the sweep some six
minutes later, and a client that sent it again in that time was told Sakha was still
answering, which nobody was (report 28 section 12.5). `taken_by` names the process that took
the message: an executor id, no content, written with the message and never changed. A
process holds an advisory lock named after its id for as long as it lives
(`pa_sakha_api.alive`), so whoever finds a message unanswered can tell whether its turn can
still be running.

Revision ID: 0048
Revises: 0047
"""

import sqlalchemy as sa
from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("taken_by", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "taken_by")
