"""Sign-in by invitation (ADR 0039): one row per device a person signs in on.

A row is born when the founder makes an invitation (`python -m pa_sakha_core.beta invite`):
it holds the code's hash. The sign-in page turns the code into a grant bound to the device's
PKCE challenge; the token exchange turns the grant into an access and a refresh token. Only
SHA-256 hashes are stored, never a code or a token. Rows are found by hash before anyone's
`app.user_id` is known, so the lookups are SECURITY DEFINER functions, as identity_user_id is;
everything after a lookup runs in the person's own session under forced RLS. Every time is the
database's clock, so the app's never has to agree with it.

Revision ID: 0066
Revises: 0065
"""

import sqlalchemy as sa
from alembic import op

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
CURRENT_USER = "NULLIF(current_setting('app.user_id', true), '')::uuid"
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "sign_ins",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("code_hash", sa.Text(), unique=True),
        sa.Column("code_expires_at", TS),
        sa.Column("grant_hash", sa.Text(), unique=True),
        sa.Column("grant_challenge", sa.Text()),
        sa.Column("grant_expires_at", TS),
        sa.Column("access_hash", sa.Text(), unique=True),
        sa.Column("access_expires_at", TS),
        sa.Column("refresh_hash", sa.Text(), unique=True),
        sa.Column("refresh_expires_at", TS),
        sa.Column("signed_in_at", TS),
        sa.Column("revoked_at", TS),
    )
    op.create_index("ix_sign_ins_user_id", "sign_ins", ["user_id"])
    op.execute("ALTER TABLE sign_ins ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sign_ins FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY sign_ins_owner ON sign_ins USING (user_id = {CURRENT_USER})")
    owner = op.get_bind().scalar(sa.text("SELECT current_user"))
    quoted_owner = op.get_bind().dialect.identifier_preparer.quote(owner)
    # The lookups below run as the owner, which on RDS cannot bypass row security.
    op.execute(
        f"CREATE POLICY sign_ins_definer_read ON sign_ins FOR SELECT TO {quoted_owner} USING (true)"
    )
    op.execute(
        f"CREATE POLICY sign_ins_definer_update ON sign_ins FOR UPDATE TO {quoted_owner} "
        "USING (true)"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON sign_ins TO {APP_ROLE}")
    for function in (
        # An unused, unexpired code becomes a grant for one challenge, for five minutes.
        """
        CREATE FUNCTION sign_in_grant(p_code_hash text, p_grant_hash text, p_challenge text)
        RETURNS boolean
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH granted AS (
            UPDATE public.sign_ins
               SET grant_hash = p_grant_hash, grant_challenge = p_challenge,
                   grant_expires_at = now() + interval '5 minutes'
             WHERE code_hash = p_code_hash AND code_expires_at > now()
               AND access_hash IS NULL AND revoked_at IS NULL
            RETURNING 1)
          SELECT EXISTS (SELECT 1 FROM granted)
        $$
        """,
        """
        CREATE FUNCTION sign_in_by_grant(p_grant_hash text)
        RETURNS TABLE (id uuid, user_id uuid, challenge text)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT s.id, s.user_id, s.grant_challenge FROM public.sign_ins s
           WHERE s.grant_hash = p_grant_hash AND s.grant_expires_at > now()
             AND s.access_hash IS NULL AND s.revoked_at IS NULL
        $$
        """,
        """
        CREATE FUNCTION sign_in_by_access(p_access_hash text)
        RETURNS TABLE (id uuid, subject text, expires_at timestamptz)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT s.id, s.subject, s.access_expires_at FROM public.sign_ins s
           WHERE s.access_hash = p_access_hash AND s.access_expires_at > now()
             AND s.revoked_at IS NULL
        $$
        """,
        """
        CREATE FUNCTION sign_in_by_refresh(p_refresh_hash text)
        RETURNS TABLE (id uuid, user_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT s.id, s.user_id FROM public.sign_ins s
           WHERE s.refresh_hash = p_refresh_hash AND s.refresh_expires_at > now()
             AND s.revoked_at IS NULL
        $$
        """,
        """
        CREATE FUNCTION sign_in_revoke(p_id uuid) RETURNS void
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          UPDATE public.sign_ins SET revoked_at = now() WHERE id = p_id AND revoked_at IS NULL
        $$
        """,
    ):
        op.execute(function)
    for signature in (
        "sign_in_grant(text, text, text)",
        "sign_in_by_grant(text)",
        "sign_in_by_access(text)",
        "sign_in_by_refresh(text)",
        "sign_in_revoke(uuid)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO {APP_ROLE}")


def downgrade() -> None:
    for signature in (
        "sign_in_revoke(uuid)",
        "sign_in_by_refresh(text)",
        "sign_in_by_access(text)",
        "sign_in_by_grant(text)",
        "sign_in_grant(text, text, text)",
    ):
        op.execute(f"DROP FUNCTION {signature}")
    op.drop_table("sign_ins")
