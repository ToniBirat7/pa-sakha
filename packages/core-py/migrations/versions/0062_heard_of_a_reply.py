"""How much of a spoken reply the person heard before they talked over it or stopped it.

Sealed in its own column with the person's key, so the message itself stays as written: the
app may set `heard`, and no other column of a message is granted to it (as 0050 did for
`taken_by`). The rotator seals it again under a new key with the rest.

Revision ID: 0062
Revises: 0061
"""

import sqlalchemy as sa
from alembic import op

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
ROTATOR = "pa_sakha_rotator"


def upgrade() -> None:
    op.add_column("messages", sa.Column("heard", sa.LargeBinary(), nullable=True))
    op.execute(f"GRANT UPDATE (heard) ON messages TO {APP_ROLE}")
    op.execute(f"GRANT SELECT (heard), UPDATE (heard) ON messages TO {ROTATOR}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT (heard), UPDATE (heard) ON messages FROM {ROTATOR}")
    op.execute(f"REVOKE UPDATE (heard) ON messages FROM {APP_ROLE}")
    op.drop_column("messages", "heard")
