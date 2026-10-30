"""Exercise every person's table through the app role, including tables added later."""

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from uuid import uuid7

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

# The sign-in lookup is SECURITY DEFINER and needs its owner to bypass RLS.
# The app role is still subject to the policy on identities (migration 0002).
UNFORCED = {"identities"}


def _sample(table: str, name: str, data_type: str, checks: Sequence[str], user: object) -> object:
    if name in ("user_id", "participant_id") or (table == "users" and name == "id"):
        return user
    if data_type == "uuid":
        return uuid7()
    if data_type == "bytea":
        return b"isolation probe"
    if data_type == "boolean":
        return False
    if data_type in ("smallint", "integer", "bigint", "numeric"):
        return 1
    if data_type == "date":
        return date(2026, 1, 1)
    if data_type.startswith("timestamp"):
        return datetime(2026, 1, 1, tzinfo=UTC)
    if data_type.startswith("time"):
        return time(12)
    if data_type == "ARRAY":
        return []
    if data_type in ("json", "jsonb"):
        return "{}"
    for check in checks:
        if re.search(rf"\b{re.escape(name)}\b", check):
            choices = re.findall(r"'((?:[^']|'')*)'", check)
            if choices:
                return choices[0].replace("''", "'")
    return f"isolation-{uuid7()}"


async def test_every_user_table_has_a_policy_grant_and_hides_another_users_row(
    owner_engine: AsyncEngine,
) -> None:
    alice, bob = uuid7(), uuid7()
    async with owner_engine.connect() as db:
        transaction = await db.begin()
        try:
            tables = (
                await db.execute(
                    text(
                        """
                        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                               CASE WHEN c.relname = 'users' THEN 'id'
                                    WHEN EXISTS (
                                        SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
                                          AND a.attname = 'user_id' AND NOT a.attisdropped)
                                    THEN 'user_id' ELSE 'participant_id' END AS owner_column,
                               has_table_privilege('pa_sakha_app', c.oid, 'SELECT') AS can_read
                          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                         WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
                           AND (c.relname = 'users' OR EXISTS (
                               SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
                                 AND a.attname IN ('user_id', 'participant_id')
                                 AND NOT a.attisdropped))
                         ORDER BY c.relname
                        """
                    )
                )
            ).all()
            assert len(tables) > 30
            missing_read = [table for table, _, _, _, can_read in tables if not can_read]
            assert not missing_read, f"pa_sakha_app lacks SELECT on: {', '.join(missing_read)}"
            for table, enabled, forced, column, _ in tables:
                assert enabled and (forced or table in UNFORCED), table
                policies = (
                    await db.execute(
                        text(
                            """
                            SELECT policyname, cmd, roles, permissive, qual, with_check
                              FROM pg_policies
                             WHERE schemaname = 'public' AND tablename = :table
                            """
                        ),
                        {"table": table},
                    )
                ).all()
                assert any(
                    command in ("ALL", "SELECT")
                    and ("public" in roles or "pa_sakha_app" in roles)
                    and column in (qual or "")
                    and "app.user_id" in (qual or "")
                    for _, command, roles, _, qual, _ in policies
                ), table
                for name, command, roles, permissive, qual, with_check in policies:
                    if (
                        permissive == "PERMISSIVE"
                        and command in ("ALL", "INSERT", "UPDATE")
                        and ("public" in roles or "pa_sakha_app" in roles)
                    ):
                        # PostgreSQL uses USING when WITH CHECK is omitted.
                        check = with_check if with_check is not None else qual or ""
                        assert (
                            re.search(rf"\b{re.escape(column)}\b", check) and "app.user_id" in check
                        ), (
                            table,
                            name,
                            check,
                        )

            # These are synthetic rows only for this rollback-only transaction.
            # Replica mode suppresses foreign-key and application triggers, allowing every
            # relation to be probed without constructing a whole person's history.
            # A non-superuser owner still needs the person's context under forced RLS.
            await db.execute(
                text("SELECT set_config('app.user_id', :user_id, true)"),
                {"user_id": str(alice)},
            )
            await db.execute(text("SET LOCAL session_replication_role = replica"))
            for table, _, _, column, _ in tables:
                columns = (
                    await db.execute(
                        text(
                            """
                            SELECT column_name, data_type FROM information_schema.columns
                             WHERE table_schema = 'public' AND table_name = :table
                               AND is_nullable = 'NO' AND column_default IS NULL
                               AND is_generated = 'NEVER'
                             ORDER BY ordinal_position
                            """
                        ),
                        {"table": table},
                    )
                ).all()
                checks = (
                    await db.scalars(
                        text(
                            """
                            SELECT pg_get_constraintdef(k.oid) FROM pg_constraint k
                             WHERE k.conrelid = to_regclass(:table) AND k.contype = 'c'
                            """
                        ),
                        {"table": table},
                    )
                ).all()
                values = {name: _sample(table, name, kind, checks, alice) for name, kind in columns}
                values[column] = alice
                names = ", ".join(values)
                binds = ", ".join(f":{name}" for name in values)
                await db.execute(text(f"INSERT INTO {table} ({names}) VALUES ({binds})"), values)

            await db.execute(text("SET LOCAL session_replication_role = origin"))
            await db.execute(text("SET LOCAL ROLE pa_sakha_app"))
            for person, visible in ((bob, 0), (alice, 1)):
                await db.execute(
                    text("SELECT set_config('app.user_id', :user_id, true)"),
                    {"user_id": str(person)},
                )
                for table, _, _, column, _ in tables:
                    count = await db.scalar(
                        text(f"SELECT count(*) FROM {table} WHERE {column} = :owner"),
                        {"owner": alice},
                    )
                    assert count == visible, table
        finally:
            await transaction.rollback()
