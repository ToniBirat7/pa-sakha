"""Pictures that wait to be read (B6, #118, report 26).

A picture is kept unread and read afterwards by a workflow, so the app role may now write
what a reading changes on its row: the page count, the status and the hidden characters.
Nothing else of an attachment can be updated by it.

`unread_pictures(since)` is a SECURITY DEFINER lookup for the sweep that reads what a
queueing or a busy model left unread: ids only, of pictures kept from `since` on.

Revision ID: 0038
Revises: 0037
"""

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"


def upgrade() -> None:
    op.execute(f"GRANT UPDATE (pages, status, hidden_chars) ON attachments TO {APP_ROLE}")
    op.execute(
        f"""
        CREATE FUNCTION unread_pictures(since timestamptz)
        RETURNS TABLE (user_id uuid, attachment_id uuid) {DEFINER} AS $$
          SELECT a.user_id, a.id FROM public.attachments a
          WHERE a.mime = 'image/jpeg' AND a.pages = 0 AND a.created_at >= since
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION unread_pictures(timestamptz) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION unread_pictures(timestamptz) TO {APP_ROLE}")


def downgrade() -> None:
    op.execute("DROP FUNCTION unread_pictures(timestamptz)")
    op.execute(f"REVOKE UPDATE (pages, status, hidden_chars) ON attachments FROM {APP_ROLE}")
