"""Client-made ids on captures and messages (ADR 0030): a retry is not a second message.

A client mints an id before it sends a capture or a chat message and sends the same id when
it tries again (a dropped connection, an offline queue). The id is kept beside the row, unique
per user, so the second arrival finds the first and returns its result. It is not the row id:
row ids stay server-made, in time order, and sealed content stays bound to them (ADR 0017).

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("events", "messages"):
        op.add_column(table, sa.Column("client_id", sa.Uuid(), nullable=True))
        op.create_index(
            f"uq_{table}_user_id_client_id",
            table,
            ["user_id", "client_id"],
            unique=True,
            postgresql_where=sa.text("client_id IS NOT NULL"),
        )


def downgrade() -> None:
    for table in ("events", "messages"):
        op.drop_index(f"uq_{table}_user_id_client_id", table_name=table)
        op.drop_column(table, "client_id")
