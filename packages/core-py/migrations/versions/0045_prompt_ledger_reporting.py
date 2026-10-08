"""The operator names a bad writer (ADR 0030, report 19 section 5).

Each model call records the registry version and the hash of the instructions it ran under
(migration 0031). After a bad prompt or model deploy the operator finds which hash went wrong
before sending its facts back (`memory.revert`), so the reporting role reads both columns. They
name our own instructions, never anything a person wrote.

Revision ID: 0045
Revises: 0044
"""

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None

REPORTING = "pa_sakha_reporting"


def upgrade() -> None:
    op.execute(f"GRANT SELECT (registry_version, prompt) ON model_calls TO {REPORTING}")


def downgrade() -> None:
    op.execute(f"REVOKE SELECT (registry_version, prompt) ON model_calls FROM {REPORTING}")
