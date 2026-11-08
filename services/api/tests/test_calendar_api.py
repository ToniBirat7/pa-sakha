"""Google Calendar through the API (#33): consent round trip, sync by workflow, today's events,
push notifications, and disconnecting."""

import asyncio
import hashlib
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx2
import pytest
from api_harness import Api
from dbos import DBOS
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_api.workflows import enqueue_calendar_sync
from pa_sakha_core.connectors.calendar import Vault, connect
from pa_sakha_core.connectors.google import GoogleEvent
from pa_sakha_core.connectors.google_fake import FakeGoogleCalendar
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db import erasures, undone
from pa_sakha_core.db.accounts import create_account, find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Connection
from pa_sakha_core.db.session import user_session
from pa_sakha_core.documents import LocalBlobStore
from pa_sakha_core.memory.store import Sealer
from pa_sakha_core.settings import Settings

KTM = ZoneInfo("Asia/Kathmandu")
HOOK = "https://api.pasakha.invalid/v1/webhooks/google-calendar"
Sessions = async_sessionmaker[AsyncSession]


class CalendarApi(Api):
    google: FakeGoogleCalendar
    keyring: Keyring


@pytest.fixture(scope="module")
async def calendar(database_url: str, sessions: Sessions) -> AsyncIterator[CalendarApi]:
    google = FakeGoogleCalendar()
    now = datetime.now(UTC).astimezone(KTM)
    start = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    if start.date() != now.date():  # late at night: keep the event today
        start = now.replace(hour=23, minute=0, second=0, microsecond=0)
    google.put(
        GoogleEvent("standup", False, "Standup with Ram", "", start, start + timedelta(minutes=30))
    )
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        environment="test",
        database_url=database_url,
        google_calendar_webhook=HOOK,
    )
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    workos = FakeWorkos()
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos, google=google)
    transport = httpx2.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        api = CalendarApi(client, workos, app)
        api.google, api.keyring = google, keyring
        yield api


async def _until(check: Callable[[], Awaitable[bool]], seconds: float = 15) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if await check():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("condition never held")


async def _connect(api: CalendarApi, headers: dict[str, str]) -> httpx2.Response:
    start = await api.client.get("/v1/connectors/google/connect", headers=headers)
    assert start.status_code == 302
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    code = api.google.issue_code()
    return await api.client.get(
        "/v1/connectors/google/callback", params={"code": code, "state": state}, headers=headers
    )


async def _handoff_consent(api: CalendarApi, phone: dict[str, str]) -> str:
    issued = await api.client.post("/v1/connectors/google/handoff", headers=phone)
    assert issued.status_code == 200
    start = await api.client.get(_path(issued.json()["url"]))
    assert start.status_code == 302
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = await api.client.get(
        "/v1/connectors/google/callback",
        params={"code": api.google.issue_code(), "state": state},
    )
    assert back.status_code == 302
    assert urlsplit(back.headers["location"]).path == "/oauth/callback"
    assert parse_qs(urlsplit(back.headers["location"]).query)["calendar"] == ["pending"]
    return parse_qs(urlsplit(back.headers["location"]).query)["calendar_finish"][0]


async def _settings(api: CalendarApi, headers: dict[str, str]) -> None:
    body = {"timezone": "Asia/Kathmandu"}
    assert (await api.client.put("/v1/me/settings", headers=headers, json=body)).status_code == 200


def _path(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.path}?{parsed.query}"


async def test_phone_handoff_connects_its_owner_without_a_browser_session(
    calendar: CalendarApi, owner_engine: AsyncEngine
) -> None:
    phone = await calendar.adult("user_handoff_phone")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    assert issued.status_code == 200
    url = str(issued.json()["url"])
    code = parse_qs(urlsplit(url).query)["handoff"][0]
    assert len(code) > 32
    async with owner_engine.connect() as db:
        stored = (await db.execute(text("SELECT code_hash FROM calendar_handoffs"))).scalars().all()
    assert hashlib.sha256(code.encode()).hexdigest() in stored
    assert code not in stored
    start = await calendar.client.get(_path(url))
    assert start.status_code == 302
    assert (await calendar.client.get(_path(url))).status_code == 400
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    back = await calendar.client.get(
        "/v1/connectors/google/callback",
        params={"code": calendar.google.issue_code(), "state": state},
    )
    assert parse_qs(urlsplit(back.headers["location"]).query)["calendar"] == ["pending"]
    assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
        "status"
    ] == "not_connected"
    finish_code = parse_qs(urlsplit(back.headers["location"]).query)["calendar_finish"][0]
    async with owner_engine.connect() as db:
        pending = (
            await db.execute(
                text(
                    "SELECT code_hash, content FROM pending_calendar_connections "
                    "WHERE code_hash = :hash"
                ),
                {"hash": hashlib.sha256(finish_code.encode()).hexdigest()},
            )
        ).one()
    assert pending.code_hash != finish_code
    assert b"refresh-" not in pending.content
    assert (
        await calendar.client.post(
            "/v1/connectors/google/handoff/finish", headers=phone, json={"code": finish_code}
        )
    ).status_code == 204
    assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
        "status"
    ] == "connected"


async def test_expired_handoff_is_refused_and_removed(
    calendar: CalendarApi, owner_engine: AsyncEngine
) -> None:
    phone = await calendar.adult("user_handoff_expired")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    url = str(issued.json()["url"])
    code = parse_qs(urlsplit(url).query)["handoff"][0]
    digest = hashlib.sha256(code.encode()).hexdigest()
    async with owner_engine.begin() as db:
        await db.execute(
            text(
                "UPDATE calendar_handoffs SET expires_at = now() - interval '1 second' "
                "WHERE code_hash = :hash"
            ),
            {"hash": digest},
        )
    assert (await calendar.client.get(_path(url))).status_code == 400
    async with owner_engine.connect() as db:
        left = await db.scalar(
            text("SELECT count(*) FROM calendar_handoffs WHERE code_hash = :hash"),
            {"hash": digest},
        )
    assert left == 0


async def test_two_browser_requests_cannot_use_one_handoff(calendar: CalendarApi) -> None:
    phone = await calendar.adult("user_handoff_race")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    path = _path(issued.json()["url"])
    first, second = await asyncio.gather(calendar.client.get(path), calendar.client.get(path))
    assert sorted((first.status_code, second.status_code)) == [302, 400]


async def _web_sign_in(api: CalendarApi, subject: str) -> None:
    login = await api.client.get("/v1/auth/web/login")
    state = parse_qs(urlsplit(login.headers["location"]).query)["state"][0]
    back = await api.client.get(
        "/v1/auth/web/callback",
        params={"code": api.workos.issue_code(subject), "state": state},
    )
    assert back.status_code == 302


async def test_handoff_uses_phone_owner_even_with_another_browser_account(
    calendar: CalendarApi,
    owner_engine: AsyncEngine,
) -> None:
    phone = await calendar.adult("user_handoff_owner")
    browser = await calendar.adult("user_handoff_browser")
    await _web_sign_in(calendar, "user_handoff_browser")
    assert (
        await calendar.client.post(
            "/v1/connectors/google/handoff", headers={"X-Pa-Sakha-Csrf": "1"}
        )
    ).status_code == 401
    finish_code = await _handoff_consent(calendar, phone)
    assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
        "status"
    ] == "not_connected"
    assert (await calendar.client.get("/v1/connectors", headers=browser)).json()[0][
        "status"
    ] == "not_connected"
    refused = await calendar.client.post(
        "/v1/connectors/google/handoff/finish", headers=browser, json={"code": finish_code}
    )
    assert refused.status_code == 400
    async with owner_engine.connect() as db:
        assert (
            await db.scalar(
                text("SELECT count(*) FROM pending_calendar_connections WHERE code_hash = :digest"),
                {"digest": hashlib.sha256(finish_code.encode()).hexdigest()},
            )
            == 0
        )
    reused = await calendar.client.post(
        "/v1/connectors/google/handoff/finish", headers=phone, json={"code": finish_code}
    )
    assert reused.status_code == refused.status_code
    assert reused.json() == refused.json()
    assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
        "status"
    ] == "not_connected"

    web_start = await calendar.client.get("/v1/connectors/google/connect")
    web_state = parse_qs(urlsplit(web_start.headers["location"]).query)["state"][0]
    web_back = await calendar.client.get(
        "/v1/connectors/google/callback",
        params={"code": calendar.google.issue_code(), "state": web_state},
    )
    assert web_back.headers["location"].endswith("?calendar=connected")
    assert (await calendar.client.get("/v1/connectors", headers=browser)).json()[0][
        "status"
    ] == "connected"


async def test_finish_without_consent_twice_or_after_expiry(
    calendar: CalendarApi, owner_engine: AsyncEngine
) -> None:
    phone = await calendar.adult("user_handoff_finish_cases")
    missing = await calendar.client.post(
        "/v1/connectors/google/handoff/finish", headers=phone, json={"code": "x" * 43}
    )
    assert missing.status_code == 400
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    url: str = issued.json()["url"]
    handoff_code = parse_qs(urlsplit(url).query)["handoff"][0]
    without_consent = await calendar.client.post(
        "/v1/connectors/google/handoff/finish", headers=phone, json={"code": handoff_code}
    )
    assert without_consent.json() == missing.json()
    first_code = await _handoff_consent(calendar, phone)
    finish = "/v1/connectors/google/handoff/finish"
    used = await calendar.client.post(finish, headers=phone, json={"code": first_code})
    assert used.status_code == 204
    twice = await calendar.client.post(finish, headers=phone, json={"code": first_code})
    assert twice.status_code == missing.status_code
    assert twice.json() == missing.json()

    second_code = await _handoff_consent(calendar, phone)
    digest = hashlib.sha256(second_code.encode()).hexdigest()
    async with owner_engine.begin() as db:
        await db.execute(
            text(
                "UPDATE pending_calendar_connections SET expires_at = now() - interval '1 second' "
                "WHERE code_hash = :digest"
            ),
            {"digest": digest},
        )
    expired = await calendar.client.post(finish, headers=phone, json={"code": second_code})
    assert expired.status_code == missing.status_code
    assert expired.json() == missing.json()
    async with owner_engine.connect() as db:
        assert (
            await db.scalar(
                text("SELECT count(*) FROM pending_calendar_connections WHERE code_hash = :digest"),
                {"digest": digest},
            )
            == 0
        )

    purge_code = await _handoff_consent(calendar, phone)
    purge_hash = hashlib.sha256(purge_code.encode()).hexdigest()
    async with owner_engine.begin() as db:
        await db.execute(
            text(
                "UPDATE pending_calendar_connections SET expires_at = now() - interval '1 second' "
                "WHERE code_hash = :digest"
            ),
            {"digest": purge_hash},
        )
        assert await db.scalar(text("SELECT purge_pending_calendar_connections()")) == 1


async def test_account_deletion_removes_pending_connection(
    calendar: CalendarApi, sessions: Sessions, owner_engine: AsyncEngine, tmp_path: Path
) -> None:
    phone = await calendar.adult("user_handoff_pending_deleted")
    finish_code = await _handoff_consent(calendar, phone)
    user_id = await find_identity(sessions, "workos", "user_handoff_pending_deleted")
    assert user_id is not None
    async with owner_engine.connect() as db:
        assert (
            await db.scalar(
                text("SELECT count(*) FROM pending_calendar_connections WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            == 1
        )
    await erasures.erase(sessions, calendar.keyring, LocalBlobStore(tmp_path), user_id)
    async with owner_engine.connect() as db:
        assert (
            await db.scalar(
                text("SELECT count(*) FROM pending_calendar_connections WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
            == 0
        )
    assert (
        await calendar.client.post(
            "/v1/connectors/google/handoff/finish", headers=phone, json={"code": finish_code}
        )
    ).status_code == 401


async def test_a_web_flow_refuses_a_switched_browser_account(calendar: CalendarApi) -> None:
    first = await calendar.adult("user_web_flow_first")
    await calendar.adult("user_web_flow_second")
    await _web_sign_in(calendar, "user_web_flow_first")
    start = await calendar.client.get("/v1/connectors/google/connect")
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    await _web_sign_in(calendar, "user_web_flow_second")
    refused = await calendar.client.get(
        "/v1/connectors/google/callback",
        params={"code": calendar.google.issue_code(), "state": state},
    )
    assert refused.status_code == 403
    assert (await calendar.client.get("/v1/connectors", headers=first)).json()[0][
        "status"
    ] == "not_connected"


async def test_handoff_callback_rechecks_adult_status(
    calendar: CalendarApi, sessions: Sessions, owner_engine: AsyncEngine
) -> None:
    phone = await calendar.adult("user_handoff_restricted")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    start = await calendar.client.get(_path(issued.json()["url"]))
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    user_id = await find_identity(sessions, "workos", "user_handoff_restricted")
    assert user_id is not None
    async with owner_engine.begin() as db:
        await db.execute(
            text("UPDATE users SET restricted_at = now() WHERE id = :user_id"),
            {"user_id": user_id},
        )
    refused = await calendar.client.get(
        "/v1/connectors/google/callback",
        params={"code": calendar.google.issue_code(), "state": state},
    )
    assert refused.status_code == 403


async def test_account_deletion_removes_outstanding_handoffs(
    calendar: CalendarApi,
    sessions: Sessions,
    owner_engine: AsyncEngine,
    tmp_path: Path,
) -> None:
    phone = await calendar.adult("user_handoff_deleted")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    url = issued.json()["url"]
    user_id = await find_identity(sessions, "workos", "user_handoff_deleted")
    assert user_id is not None
    await erasures.erase(sessions, calendar.keyring, LocalBlobStore(tmp_path), user_id)
    assert (await calendar.client.get(_path(url))).status_code == 400
    async with owner_engine.connect() as db:
        left = await db.scalar(
            text("SELECT count(*) FROM calendar_handoffs WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
    assert left == 0


async def test_connecting_syncs_and_shows_todays_events(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    headers = await calendar.adult("user_calendar")
    await _settings(calendar, headers)
    before = (await calendar.client.get("/v1/connectors", headers=headers)).json()
    assert before == [{"provider": "google_calendar", "status": "not_connected", "synced_at": None}]
    back = await _connect(calendar, headers)
    assert back.status_code == 302
    assert back.headers["location"] == "http://localhost:5173/settings?calendar=connected"

    async def synced() -> bool:
        today = (await calendar.client.get("/v1/calendar/today", headers=headers)).json()
        return [e["title"] for e in today] == ["Standup with Ram"]

    await _until(synced)
    status = (await calendar.client.get("/v1/connectors", headers=headers)).json()[0]
    assert status["status"] == "connected" and status["synced_at"] is not None
    user_id = await find_identity(sessions, "workos", "user_calendar")
    assert user_id is not None
    # A push channel, since a webhook URL is set.
    assert len(await _own_channels(calendar, sessions, user_id)) == 1


async def test_a_push_notification_brings_in_a_new_event(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    headers = await calendar.adult("user_pushed")
    await _settings(calendar, headers)
    await _connect(calendar, headers)
    user_id = await find_identity(sessions, "workos", "user_pushed")
    assert user_id is not None

    async def watched() -> bool:
        return bool(await _own_channels(calendar, sessions, user_id))

    await _until(watched)
    # The person's first sync is done once its channel exists, so a new event is not in it.
    channel = (await _own_channels(calendar, sessions, user_id))[0]
    today = datetime.now(UTC).astimezone(KTM)
    end = today.replace(hour=23, minute=59, second=0, microsecond=0)
    calendar.google.put(
        GoogleEvent("late", False, "Late call", "", end - timedelta(minutes=5), end)
    )
    forged = {
        "X-Goog-Channel-ID": channel,
        "X-Goog-Channel-Token": "forged",
        "X-Goog-Resource-State": "exists",
    }
    assert (
        await calendar.client.post("/v1/webhooks/google-calendar", headers=forged)
    ).status_code == 200
    await asyncio.sleep(1)
    titles = [
        e["title"]
        for e in (await calendar.client.get("/v1/calendar/today", headers=headers)).json()
    ]
    assert "Late call" not in titles  # a forged notification syncs nothing
    token = await _channel_token(calendar, sessions, channel)
    real = forged | {"X-Goog-Channel-Token": token}
    assert (
        await calendar.client.post("/v1/webhooks/google-calendar", headers=real)
    ).status_code == 200

    async def arrived() -> bool:
        today = (await calendar.client.get("/v1/calendar/today", headers=headers)).json()
        return "Late call" in [e["title"] for e in today]

    await _until(arrived)
    # A change a few seconds after that sync, in the same minute: under one id a minute
    # its push was taken for the finished sync and nothing read it.
    calendar.google.put(
        GoogleEvent("later", False, "Later call", "", end - timedelta(minutes=2), end)
    )
    assert (
        await calendar.client.post("/v1/webhooks/google-calendar", headers=real)
    ).status_code == 200

    async def also() -> bool:
        today = (await calendar.client.get("/v1/calendar/today", headers=headers)).json()
        return "Later call" in [e["title"] for e in today]

    await _until(also)


async def _own_channels(api: CalendarApi, sessions: Sessions, user_id: UUID) -> list[str]:
    # The fake is shared by the module's tests, whose syncs may still be running.
    owned: list[str] = []
    async with sessions() as db:
        for channel in list(api.google.watched):
            owner = (
                await db.execute(text("SELECT * FROM calendar_channel_owner(:c)"), {"c": channel})
            ).first()
            if owner is not None and owner[0] == user_id:
                owned.append(channel)
    return owned


async def _channel_token(api: CalendarApi, sessions: Sessions, channel: str) -> str:
    async with sessions() as db:
        owner = (
            await db.execute(text("SELECT * FROM calendar_channel_owner(:c)"), {"c": channel})
        ).first()
    assert owner is not None
    async with user_session(sessions, owner[0]) as db:
        row = await db.get(Connection, owner[1])
        assert row is not None
        vault = await Sealer(db, api.keyring, owner[0]).open(
            Vault, "connections", row.id, row.content
        )
    assert vault.channel_token
    return vault.channel_token


async def test_a_calendar_whose_keys_are_gone_is_not_retried(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    # Sealed under another root key, as an account whose key is shredded: no retry can read
    # it, and retries would hold a queue worker for twenty seconds each.
    lost = Keyring(LocalKeyWrapper(os.urandom(32)))
    user = await create_account(sessions, lost)
    async with user_session(sessions, user) as db:
        await connect(db, lost, user, "refresh")
    await enqueue_calendar_sync(user, "lost")
    result = DBOS.get_result_async(f"calendar-{user}-lost")
    assert await asyncio.wait_for(result, 5) == "unreadable"


async def test_declining_and_disconnecting(calendar: CalendarApi) -> None:
    headers = await calendar.adult("user_declines")
    start = await calendar.client.get("/v1/connectors/google/connect", headers=headers)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    declined = await calendar.client.get(
        "/v1/connectors/google/callback",
        params={"error": "access_denied", "state": state},
        headers=headers,
    )
    assert declined.headers["location"].endswith("?calendar=declined")
    wrong_state = await calendar.client.get(
        "/v1/connectors/google/callback", params={"code": "x", "state": "nope"}, headers=headers
    )
    assert wrong_state.status_code == 400
    await _connect(calendar, headers)
    before = len(calendar.google.revoked)
    assert (
        await calendar.client.delete("/v1/connectors/google", headers=headers)
    ).status_code == 204
    assert len(calendar.google.revoked) == before + 1
    status = (await calendar.client.get("/v1/connectors", headers=headers)).json()[0]["status"]
    assert status == "not_connected"
    assert (
        await calendar.client.delete("/v1/connectors/google", headers=headers)
    ).status_code == 404


async def test_without_a_google_client_the_calendar_is_off(api: Api) -> None:
    headers = await api.adult("user_no_google")
    response = await api.client.get("/v1/connectors/google/connect", headers=headers)
    assert response.status_code == 503
    # Nor is a hand-off code issued that would only open the browser on that refusal.
    response = await api.client.post("/v1/connectors/google/handoff", headers=headers)
    assert response.status_code == 503


async def test_another_api_instance_consumes_the_same_handoff_once(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    phone = await calendar.adult("user_handoff_other_process")
    issued = await calendar.client.post("/v1/connectors/google/handoff", headers=phone)
    assert calendar.app is not None
    other = create_app(
        calendar.app.state.settings,
        sessions=sessions,
        keyring=calendar.keyring,
        provider=calendar.workos,
        google=calendar.google,
        blobs=calendar.app.state.blobs,
        run_workflows=False,
    )
    async with (
        other.router.lifespan_context(other),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=other), base_url="http://test"
        ) as client,
    ):
        start = await client.get(_path(issued.json()["url"]))
        assert start.status_code == 302
        assert (await calendar.client.get(_path(issued.json()["url"]))).status_code == 400
        state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
        back = await client.get(
            "/v1/connectors/google/callback",
            params={"code": calendar.google.issue_code(), "state": state},
        )
        finish_code = parse_qs(urlsplit(back.headers["location"]).query)["calendar_finish"][0]
        assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
            "status"
        ] == "not_connected"
        finish = "/v1/connectors/google/handoff/finish"
        assert (
            await calendar.client.post(finish, headers=phone, json={"code": finish_code})
        ).status_code == 204
        reused = await client.post(finish, headers=phone, json={"code": finish_code})
        assert reused.status_code == 400
    # The second app's stop leaves the first its store for the notes of what people delete.
    kept = undone.keep_in(None)
    undone.keep_in(kept)
    assert kept is calendar.app.state.blobs
    assert (await calendar.client.get("/v1/connectors", headers=phone)).json()[0][
        "status"
    ] == "connected"


async def test_deleting_the_account_revokes_the_calendar_at_google(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    """The person's Google account no longer lists Sakha once their account is deleted."""
    headers = await calendar.adult("user_deletes_with_calendar")
    assert (await _connect(calendar, headers)).status_code == 302
    before = len(calendar.google.revoked)
    assert (await calendar.client.delete("/v1/me", headers=headers)).status_code == 204
    assert len(calendar.google.revoked) == before + 1
    assert await find_identity(sessions, "workos", "user_deletes_with_calendar") is None


async def test_a_disconnected_calendar_is_noted_and_disconnected_again_after_a_restore(
    calendar: CalendarApi, sessions: Sessions, tmp_path: Path
) -> None:
    blobs = LocalBlobStore(tmp_path)
    before = undone.keep_in(blobs)
    try:
        headers = await calendar.adult("user_disconnects_then_restore")
        assert (await _connect(calendar, headers)).status_code == 302
        user_id = await find_identity(sessions, "workos", "user_disconnects_then_restore")
        assert user_id is not None
        async with user_session(sessions, user_id) as db:
            kept = await db.scalar(select(Connection.id))
        assert (
            await calendar.client.delete("/v1/connectors/google", headers=headers)
        ).status_code == 204
        assert [(n.kind, n.row_id) for n in undone.notes(blobs)] == [("connection", kept)]
        # A backup still held it: the replay deletes it again, once.
        async with user_session(sessions, user_id) as db:
            db.add(Connection(id=kept, user_id=user_id, provider="google_calendar", content=b"x"))
        assert await erasures.replay_items(sessions, blobs) == (1, 1)
        assert await erasures.replay_items(sessions, blobs) == (1, 0)
    finally:
        undone.keep_in(before)
