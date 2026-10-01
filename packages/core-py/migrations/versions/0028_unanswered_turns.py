"""Turns that were never answered (ADR 0030): a narrow lookup for the sweep that finishes them.

A chat turn is one request. If the process dies after the person's message is stored and
before the reply is, the message sits unanswered and nothing knows. `unanswered_turns()` is a
SECURITY DEFINER function, like `replayable_extractions()`, so a sweep can find such messages
across users: the person's message is the last one in their conversation, older than `waited`
and younger than `within`. It returns ids and the person's time zone, never content.

Revision ID: 0028
Revises: 0027
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

APP_ROLE = "pa_sakha_app"
DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp"
SIGNATURE = "unanswered_turns(interval, interval)"


def upgrade() -> None:
    # The sweep reads the last hours of what people said, whoever said it.
    op.create_index(
        "ix_messages_said_at",
        "messages",
        ["created_at"],
        postgresql_where="role = 'user'",
    )
    op.execute(
        f"""
        CREATE FUNCTION unanswered_turns(waited interval, within interval)
        RETURNS TABLE (user_id uuid, message_id uuid, timezone text)
        {DEFINER} AS $$
          SELECT m.user_id, m.id, s.timezone
          FROM public.messages m
          LEFT JOIN public.user_settings s ON s.user_id = m.user_id
          WHERE m.role = 'user'
            AND m.created_at <= now() - waited
            AND m.created_at > now() - within
            AND NOT EXISTS (
              SELECT 1 FROM public.messages later
              WHERE later.user_id = m.user_id
                AND (later.created_at, later.id) > (m.created_at, m.id)
            )
          ORDER BY m.created_at
        $$
        """
    )
    op.execute(f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SIGNATURE}")
    op.drop_index("ix_messages_said_at", table_name="messages")
