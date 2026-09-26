"""Sign-in identities, devices, and the 18+ confirmation (#15, ADR 0011, ADR 0016).

`identities` maps an auth provider's subject to our user id. Sign-in must find that user
before any user context exists, so `identity_user_id()` is a narrow SECURITY DEFINER lookup:
exact (provider, subject) in, one user id out. The table keeps row-level security for the app
role but is not forced, so only the owner-run function can see across users.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
PLATFORMS = ("android", "ios", "windows", "macos", "linux", "web")


def upgrade() -> None:
    op.add_column("users", sa.Column("adult_confirmed_at", sa.DateTime(timezone=True)))
    op.execute(f"GRANT UPDATE (adult_confirmed_at) ON users TO {APP_ROLE}")

    op.create_table(
        "identities",
        sa.Column("provider", sa.Text(), primary_key=True),
        sa.Column("subject", sa.Text(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_identities_user_id", "identities", ["user_id"])
    op.execute("ALTER TABLE identities ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY identities_owner ON identities USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON identities TO {APP_ROLE}")
    op.execute(
        """
        CREATE FUNCTION identity_user_id(p_provider text, p_subject text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT user_id FROM public.identities WHERE provider = p_provider AND subject = p_subject
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION identity_user_id(text, text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION identity_user_id(text, text) TO {APP_ROLE}")

    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "platform IN (" + ", ".join(f"'{p}'" for p in PLATFORMS) + ")", name="platform"
        ),
    )
    op.create_index("ix_devices_user_id", "devices", ["user_id"])
    op.execute("ALTER TABLE devices ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE devices FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY devices_owner ON devices USING (user_id = {CURRENT_USER})")
    op.execute(f"GRANT SELECT, INSERT, DELETE ON devices TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (last_seen_at) ON devices TO {APP_ROLE}")


def downgrade() -> None:
    op.drop_table("devices")
    op.execute("DROP FUNCTION identity_user_id(text, text)")
    op.drop_table("identities")
    op.execute(f"REVOKE UPDATE (adult_confirmed_at) ON users FROM {APP_ROLE}")
    op.drop_column("users", "adult_confirmed_at")
