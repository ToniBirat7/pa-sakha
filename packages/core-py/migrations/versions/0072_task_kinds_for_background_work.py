"""Task rows for the work Sakha does on its own (report 52 section 4): a dump's sorting is a
task of kind `sort`, and the morning plan is started by Sakha, source `sakha`, so the chat
screens can say what is being done beside the conversation.

Revision ID: 0072
Revises: 0071
"""

from alembic import op

revision = "0072"
down_revision = "0071"
branch_labels = None
depends_on = None

KINDS = "('turn', 'plan', 'search', 'read', 'sort')"
SOURCES = "('talk', 'chat', 'sakha')"


def upgrade() -> None:
    op.drop_constraint("kind", "tasks", type_="check")
    op.create_check_constraint("kind", "tasks", f"kind IN {KINDS}")
    op.drop_constraint("source", "tasks", type_="check")
    op.create_check_constraint("source", "tasks", f"source IN {SOURCES}")


def downgrade() -> None:
    op.execute("DELETE FROM tasks WHERE kind = 'sort' OR source = 'sakha'")
    op.drop_constraint("source", "tasks", type_="check")
    op.create_check_constraint("source", "tasks", "source IN ('talk', 'chat')")
    op.drop_constraint("kind", "tasks", type_="check")
    op.create_check_constraint("kind", "tasks", "kind IN ('turn', 'plan', 'search', 'read')")
