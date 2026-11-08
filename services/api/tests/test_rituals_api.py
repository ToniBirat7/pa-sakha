from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.agent.tools import AddItem, user_tools
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DailyRitual
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.rituals import deliver_reminder, due_reminders, run_ritual
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"


def _no_model(endpoint: Endpoint) -> Any:
    raise MissingApiKeyError(endpoint.provider)


async def test_settings_rituals_items_and_nudge_feedback(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_rituals")
    assert (await api.client.get("/v1/me/settings", headers=headers)).status_code == 404
    assert (await api.client.get("/v1/rituals/today", headers=headers)).json() == []
    bad = await api.client.put("/v1/me/settings", headers=headers, json={"timezone": "Mars/Base"})
    assert bad.status_code == 422
    body = {"timezone": KTM, "morning_at": "06:45:00", "nudge_budget": 2}
    assert (await api.client.put("/v1/me/settings", headers=headers, json=body)).status_code == 200
    got = (await api.client.get("/v1/me/settings", headers=headers)).json()
    assert (got["morning_at"], got["evening_at"], got["nudge_budget"]) == (
        "06:45:00",
        "21:00:00",
        2,
    )

    user = await find_identity(sessions, PROVIDER, "user_rituals")
    assert user is not None
    add = next(t for t in user_tools(sessions, keyring, user, KTM) if t.name == "add_item")
    await add.run(AddItem(title="Renew the bus pass", due="2026-01-05T08:00", remind=True))
    await add.run(AddItem(title="Pay rent"))

    today = datetime.now(UTC).astimezone(ZoneInfo(KTM)).date()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _no_model), sessions)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", today)
    (ritual,) = (await api.client.get("/v1/rituals/today", headers=headers)).json()
    assert ritual["kind"] == "morning" and ritual["status"] == "sent"
    # Months overdue, the bus pass ranks after an undated task (fallback_plan).
    assert [p["title"] for p in ritual["priorities"]] == ["Pay rent", "Renew the bus pass"]
    stranger = await api.adult("user_other_rituals")
    other = await api.client.post(f"/v1/rituals/{ritual['id']}/accept", headers=stranger)
    assert other.status_code == 404
    mine = await api.client.post(f"/v1/rituals/{ritual['id']}/accept", headers=headers)
    assert mine.status_code == 204
    assert (await api.client.get("/v1/rituals/today", headers=headers)).json()[0]["status"] == (
        "accepted"
    )
    async with user_session(sessions, user) as db:  # accepting completes it (#48)
        assert await db.scalar(select(DailyRitual.completed_at)) is not None

    (due,) = [d for d in await due_reminders(sessions) if d.user_id == user]
    assert await deliver_reminder(sessions, keyring, due)
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    reminder = next(m for m in messages if m["kind"] == "reminder")
    # Months late, it says the time it was for.
    assert reminder["text"] == "Reminder, for 5 Jan 08:00: Renew the bus pass"
    assert reminder["nudge_id"]
    muted = await api.client.post(
        f"/v1/nudges/{reminder['nudge_id']}", headers=headers, json={"outcome": "muted"}
    )
    assert muted.status_code == 204
    assert (await api.client.get("/v1/me/settings", headers=headers)).json()["muted"] == [
        "reminder"
    ]

    item_id = ritual["priorities"][1]["item_id"]  # the bus pass
    later = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    snoozed = await api.client.post(
        f"/v1/items/{item_id}/snooze", headers=headers, json={"until": later}
    )
    assert snoozed.status_code == 204
    assert (await api.client.post(f"/v1/items/{item_id}/done", headers=headers)).status_code == 204
    assert (await api.client.post(f"/v1/items/{item_id}/done", headers=headers)).status_code == 404
    titles = [i["title"] for i in (await api.client.get("/v1/items", headers=headers)).json()]
    assert titles == ["Pay rent"]
