"""Cards the person put off with "Not now" (C1, A-60).

A card in the inbox, a question, an action waiting for approval or a fact to confirm, can be
put off: it leaves the inbox until the next ritual, and the second time until the weekly
review. A row names the card by kind and id and holds how many times it was put off and
until when; it holds no words. Row-level security is enabled and forced.

Revision ID: 0042
Revises: 0041
"""

import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "deferrals",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("times", sa.SmallInteger(), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "kind", "card_id"),
        sa.CheckConstraint("kind IN ('question', 'approval', 'fact')", name="kind"),
    )
    op.execute("ALTER TABLE deferrals ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE deferrals FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY deferrals_owner ON deferrals USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON deferrals TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (times, until) ON deferrals TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("deferrals")
