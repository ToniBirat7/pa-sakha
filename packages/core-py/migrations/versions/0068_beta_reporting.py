"""The closed beta's roster for the founder (`python -m pa_sakha_core.beta people`, ADR 0039):
the reporting role reads when each device signed in or was signed out, and which notice each
person accepted, never a code's or a token's hash.

Revision ID: 0068
Revises: 0067
"""

from alembic import op

revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None

REPORTING = "pa_sakha_reporting"


def upgrade() -> None:
    op.execute(
        f"GRANT SELECT (id, user_id, created_at, signed_in_at, revoked_at) ON sign_ins "
        f"TO {REPORTING}"
    )
    op.execute(
        f"CREATE POLICY sign_ins_reporting ON sign_ins FOR SELECT TO {REPORTING} USING (true)"
    )
    op.execute(f"GRANT SELECT (notice_version, notice_accepted_at) ON users TO {REPORTING}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT (notice_version, notice_accepted_at) ON users FROM {REPORTING}")
    op.execute("DROP POLICY sign_ins_reporting ON sign_ins")
    op.execute(
        f"REVOKE SELECT (id, user_id, created_at, signed_in_at, revoked_at) ON sign_ins "
        f"FROM {REPORTING}"
    )
