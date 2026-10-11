"""The login that runs the migrations may act as the roles it created.

The app, the rotator and reporting connect as the migrating login and take their role with
`SET ROLE` (`-c role=...`, ADR 0017). A superuser may do that; the master user of a managed
database (RDS) is not one. Since PostgreSQL 16 a login that creates a role is given only the
right to administer it, not to set role to it, so the app's first connection there would be
refused: "permission denied to set role". The grant is a no-op for a superuser.

Revision ID: 0051
Revises: 0050
"""

from alembic import op

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None

ROLES = ("pa_sakha_app", "pa_sakha_reporting", "pa_sakha_rotator")


def upgrade() -> None:
    for role in ROLES:
        op.execute(f"GRANT {role} TO CURRENT_USER WITH SET TRUE")


def downgrade() -> None:
    # The grant is part of how the roles are reached at all; nothing before this migration
    # depended on its absence.
    pass
