"""Reproduction tests for the 2026-10-29 review of 2ce7123..3d1a88e."""

import sys
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid7

import pytest
from api_harness import Api
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_api import __main__ as entry
from pa_sakha_api.app import create_app
from pa_sakha_core.chat import MessageContent
from pa_sakha_core.db import undone
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DebugRead, Message
from pa_sakha_core.db.session import user_session
from pa_sakha_core.debug import CrisisReportError, read_report
from pa_sakha_core.memory.store import Sealer

Sessions = async_sessionmaker[AsyncSession]


async def _user(api: Api, sessions: Sessions, subject: str) -> tuple[dict[str, str], UUID]:
    headers = await api.adult(subject)
    user = await find_identity(sessions, "workos", subject)
    assert user is not None
    return headers, user


async def _reply(
    sessions: Sessions,
    keyring: Keyring,
    user: UUID,
    body: str,
    *,
    crisis: bool = False,
) -> UUID:
    message_id = uuid7()
    async with user_session(sessions, user) as db:
        sealer = Sealer(db, keyring, user)
        sealed = await sealer.seal("messages", message_id, MessageContent(text=body))
        db.add(
            Message(
                id=message_id,
                user_id=user,
                role="assistant",
                kind="chat",
                crisis=crisis,
                created_at=datetime.now(UTC),
                content=sealed,
            )
        )
    return message_id


@pytest.mark.xfail(
    strict=True,
    reason=(
        "0055_reply_reports forces RLS on reply_reports without a FOR SELECT policy for "
        " the table and function owner, so reply_report_owner returns no rows when the "
        "migration owner does not have BYPASSRLS (as on RDS)."
    ),
)
async def test_reply_report_owner_under_non_bypassrls_migration_owner(
    api: Api, sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    headers, user = await _user(api, sessions, "review_rls_owner")
    message_id = await _reply(sessions, keyring, user, "One assistant reply")
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report",
        headers=headers,
        json={"reason": "other", "note": "check owner policy"},
    )
    report_id = UUID(sent.json()["id"])

    async with owner_engine.connect() as conn:
        tx = await conn.begin()
        try:
            await conn.execute(
                text(
                    "CREATE ROLE test_rds_owner NOLOGIN NOSUPERUSER NOBYPASSRLS; "
                    "GRANT USAGE ON SCHEMA public TO test_rds_owner; "
                    "ALTER TABLE public.reply_reports OWNER TO test_rds_owner; "
                    "ALTER FUNCTION public.reply_report_owner(uuid) OWNER TO test_rds_owner; "
                    "GRANT EXECUTE ON FUNCTION public.reply_report_owner(uuid) TO pa_sakha_app"
                )
            )
            await conn.execute(text("SET LOCAL ROLE pa_sakha_app"))
            found = (
                await conn.execute(
                    text("SELECT * FROM public.reply_report_owner(:r)"), {"r": report_id}
                )
            ).one_or_none()
            assert found is not None and found[0] == user
        finally:
            await tx.rollback()


@pytest.mark.xfail(
    strict=True,
    reason=(
        "debug.read_report commits DebugRead in a first transaction and leaves it "
        "committed when the second transaction aborts on a concurrent crisis turn."
    ),
)
async def test_read_report_leaves_committed_audit_row_when_second_step_aborts_on_crisis(
    api: Api, sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, user = await _user(api, sessions, "review_crisis_race")
    message_id = await _reply(sessions, keyring, user, "Reply before crisis")
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report",
        headers=headers,
        json={"reason": "unsafe", "note": "note"},
    )
    report_id = UUID(sent.json()["id"])

    import pa_sakha_core.debug as debug_mod

    original_check = debug_mod._in_crisis_window  # pyright: ignore[reportPrivateUsage]
    calls = 0

    async def concurrent_crisis_on_second_check(
        session: AsyncSession, user_id: UUID, at: datetime, marked: bool
    ) -> bool:
        nonlocal calls
        calls += 1
        if calls == 2:
            return True
        return await original_check(session, user_id, at, marked)

    monkeypatch.setattr(debug_mod, "_in_crisis_window", concurrent_crisis_on_second_check)
    with pytest.raises(CrisisReportError):
        await read_report(sessions, keyring, report_id, "asha-ops", "investigate")

    async with user_session(sessions, user) as db:
        reads = await db.scalar(
            select(func.count()).select_from(DebugRead).where(DebugRead.report_id == report_id)
        )
        assert reads == 0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "POST /v1/connectors/google/handoff omits GoogleDep, so it returns 200 and stores "
        "a handoff code even when Google Calendar is not configured (503)."
    ),
)
async def test_google_handoff_post_returns_503_when_google_calendar_is_not_configured(
    api: Api, sessions: Sessions
) -> None:
    headers, user = await _user(api, sessions, "review_handoff_no_google")
    response = await api.client.post("/v1/connectors/google/handoff", headers=headers)
    assert response.status_code == 503
    async with user_session(sessions, user) as db:
        count = await db.scalar(text("SELECT count(*) FROM calendar_handoffs"))
        assert count == 0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "__main__.only_this_machine_or_tailnet checks 100.64.0.0/10 only and rejects "
        "Tailscale IPv6 addresses in fd7a:115c:a1e0::/48."
    ),
)
def test_dev_sign_in_accepts_tailscale_ipv6_address(monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[dict[str, Any]] = []

    def run(*_args: object, **kwargs: Any) -> None:
        runs.append(kwargs)

    monkeypatch.setattr(entry.uvicorn, "run", run)
    monkeypatch.setenv("PA_SAKHA_AUTH_MODE", "dev")
    monkeypatch.setattr(sys, "argv", ["pa_sakha_api", "--host", "fd7a:115c:a1e0::1"])
    entry.main()
    assert runs[0]["host"] == "fd7a:115c:a1e0::1"


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Exiting a second create_app lifespan calls undone.keep_in(None), clearing the "
        "process-wide ContextVar for a still-running outer app so later deletions drop "
        "their undone/ blob records."
    ),
)
async def test_nested_app_lifespan_does_not_clear_undone_blobs_for_outer_app(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    assert api.app is not None
    other = create_app(
        api.app.state.settings,
        sessions=sessions,
        keyring=keyring,
        provider=api.workos,
        blobs=api.app.state.blobs,
        run_workflows=False,
    )
    try:
        async with other.router.lifespan_context(other):
            pass

        headers, user = await _user(api, sessions, "review_nested_undone")
        message_id = await _reply(sessions, keyring, user, "Reply to withdraw")
        url = f"/v1/chat/{message_id}/report"
        sent = await api.client.post(url, headers=headers, json={"reason": "other"})
        report_id = UUID(sent.json()["id"])
        assert (await api.client.delete(url, headers=headers)).status_code == 204
        assert any(
            n.kind == "report" and n.row_id == report_id and n.user_id == user
            for n in undone.notes(api.app.state.blobs)
        )
    finally:
        undone.keep_in(api.app.state.blobs)
