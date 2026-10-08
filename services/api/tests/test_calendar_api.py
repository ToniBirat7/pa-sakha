"""Google Calendar through the API (#33): consent round trip, sync by workflow, today's events,
push notifications, and disconnecting."""

import asyncio
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import httpx2
import pytest
from api_harness import Api
from dbos import DBOS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_api.workflows import enqueue_calendar_sync
from pa_sakha_core.connectors.calendar import Vault, connect
from pa_sakha_core.connectors.google import GoogleEvent
from pa_sakha_core.connectors.google_fake import FakeGoogleCalendar
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Connection
from pa_sakha_core.db.session import user_session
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


async def _settings(api: CalendarApi, headers: dict[str, str]) -> None:
    body = {"timezone": "Asia/Kathmandu"}
    assert (await api.client.put("/v1/me/settings", headers=headers, json=body)).status_code == 200


async def test_connecting_syncs_and_shows_todays_events(calendar: CalendarApi) -> None:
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
    assert len(calendar.google.watched) == 1  # a push channel, since a webhook URL is set


async def test_a_push_notification_brings_in_a_new_event(
    calendar: CalendarApi, sessions: Sessions
) -> None:
    headers = await calendar.adult("user_pushed")
    await _settings(calendar, headers)
    await _connect(calendar, headers)

    async def watched() -> bool:
        return len(calendar.google.watched) >= 2

    await _until(watched)
    today = datetime.now(UTC).astimezone(KTM)
    end = today.replace(hour=23, minute=59, second=0, microsecond=0)
    calendar.google.put(
        GoogleEvent("late", False, "Late call", "", end - timedelta(minutes=5), end)
    )
    channel = calendar.google.watched[-1]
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
