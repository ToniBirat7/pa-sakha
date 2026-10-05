"""What an account deletion still owes at the sign-in provider (report 29, L5).

Deleting an account removes our data and then queues the deletion of the person's user at the
sign-in provider. A process that ended between the two left that user in place for good: the
account was gone, so nothing could ask again. The deletion now writes a row here in the same
transaction, and the row goes once the work is queued; a sweep queues what is left.

A row holds the provider's user id and session id of someone already deleted, which lead to
nothing of ours, and no user id: there is no person left to scope it by, so the table has no
row security, like the other tables that name no user.

Revision ID: 0041
Revises: 0040
"""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"


def upgrade() -> None:
    op.create_table(
        "identity_deletions_owed",
        sa.Column("subject", sa.Text(), primary_key=True),
        sa.Column("session_id", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(f"GRANT SELECT, INSERT, DELETE ON identity_deletions_owed TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("identity_deletions_owed")
