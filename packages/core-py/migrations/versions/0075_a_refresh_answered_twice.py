"""A refresh token that was just rotated is honoured again with the same answer.

A refresh token worked once: when the web app's parallel requests found the hour's access
token expired, each refreshed with the same token, one won and the others answered 401 and
cleared the cookie, and a phone whose refresh answer was lost on the network held a spent
token and was signed out. Now a rotation keeps the hash of the token it spent and a random
salt, and the new pair is derived from the spent token and the salt (`sign_ins.rotate`), so
the spent token, sent again, gets the same pair rather than a new one. It is honoured until
the new pair has been in use for a minute (`rotation_seen_at`, set by the first use of the new
access token); a thief who refreshes first shares the session with its owner until then, and
the owner's next rotation shuts the thief out. Rows are found by hash before anyone's
`app.user_id` is known, so the lookup of a spent token is a SECURITY DEFINER function, as the
other sign-in lookups are, and the lookup by access token marks the first use as it reads.

Revision ID: 0075
Revises: 0074
"""

import sqlalchemy as sa
from alembic import op

revision = "0075"
down_revision = "0074"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
TS = sa.DateTime(timezone=True)

BY_ACCESS_BEFORE = """
CREATE OR REPLACE FUNCTION sign_in_by_access(p_access_hash text)
RETURNS TABLE (id uuid, subject text, expires_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
  SELECT s.id, s.subject, s.access_expires_at FROM public.sign_ins s
   WHERE s.access_hash = p_access_hash AND s.access_expires_at > now()
     AND s.revoked_at IS NULL
$$
"""


def upgrade() -> None:
    op.add_column("sign_ins", sa.Column("previous_refresh_hash", sa.Text(), unique=True))
    op.add_column("sign_ins", sa.Column("rotation_salt", sa.Text()))
    op.add_column("sign_ins", sa.Column("rotation_seen_at", TS))
    op.execute(
        """
        CREATE OR REPLACE FUNCTION sign_in_by_access(p_access_hash text)
        RETURNS TABLE (id uuid, subject text, expires_at timestamptz)
        LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          WITH seen AS (
            UPDATE public.sign_ins s SET rotation_seen_at = now()
             WHERE s.access_hash = p_access_hash AND s.access_expires_at > now()
               AND s.revoked_at IS NULL AND s.previous_refresh_hash IS NOT NULL
               AND s.rotation_seen_at IS NULL
            RETURNING 1)
          SELECT s.id, s.subject, s.access_expires_at FROM public.sign_ins s
           WHERE s.access_hash = p_access_hash AND s.access_expires_at > now()
             AND s.revoked_at IS NULL
        $$
        """
    )
    op.execute(
        """
        CREATE FUNCTION sign_in_by_spent_refresh(p_refresh_hash text)
        RETURNS TABLE (id uuid, user_id uuid, salt text)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
          SELECT s.id, s.user_id, s.rotation_salt FROM public.sign_ins s
           WHERE s.previous_refresh_hash = p_refresh_hash AND s.refresh_expires_at > now()
             AND s.revoked_at IS NULL
             AND (s.rotation_seen_at IS NULL OR s.rotation_seen_at > now() - interval '1 minute')
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION sign_in_by_spent_refresh(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sign_in_by_spent_refresh(text) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION sign_in_by_spent_refresh(text)")
    op.execute(BY_ACCESS_BEFORE)
    op.drop_column("sign_ins", "rotation_seen_at")
    op.drop_column("sign_ins", "rotation_salt")
    op.drop_column("sign_ins", "previous_refresh_hash")
