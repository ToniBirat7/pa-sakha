"""The turn that wrote a row (ADR 0030, A-46; report 24 section 7, items 5 and 6).

A chat turn whose process died is run again by the sweep. Until now the second run could not
tell what the first had already done, so a task the model worded differently the second time
was added twice. Each row a turn writes now carries the id of the message the turn answers: a
plain id beside the sealed content, written in the same transaction as the row. Empty for
rows written outside a chat turn and for everything written before this.

The app role already holds INSERT on these tables, which covers the new column; it gets no
UPDATE on it, so the id cannot be changed afterwards.

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

TABLES = ("items", "approvals", "questions", "audit_log")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("turn_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "turn_id")
