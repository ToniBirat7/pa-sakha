"""A report grants access to one reply and its note, with a visible read record."""

from uuid import UUID, uuid7

import pytest
from api_harness import Api
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.chat import MessageContent
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.erasures import erase, replay_items
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import DebugRead, Message, ReplyReport
from pa_sakha_core.db.session import user_session
from pa_sakha_core.db.undone import notes
from pa_sakha_core.debug import CrisisReportError, read_report
from pa_sakha_core.memory.store import Sealer

Sessions = async_sessionmaker[AsyncSession]


async def _message(
    sessions: Sessions,
    keyring: Keyring,
    user: UUID,
    text: str,
    *,
    role: str = "assistant",
    kind: str = "chat",
    crisis: bool = False,
) -> UUID:
    message_id = uuid7()
    async with user_session(sessions, user) as db:
        content = await Sealer(db, keyring, user).seal(
            "messages", message_id, MessageContent(text=text)
        )
        db.add(
            Message(
                id=message_id,
                user_id=user,
                role=role,
                kind=kind,
                crisis=crisis,
                content=content,
            )
        )
    return message_id


async def _user(api: Api, sessions: Sessions, subject: str) -> tuple[dict[str, str], UUID]:
    headers = await api.adult(subject)
    user = await find_identity(sessions, PROVIDER, subject)
    assert user is not None
    return headers, user


async def test_only_an_owned_sakha_reply_can_be_reported(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, user = await _user(api, sessions, "report_owner")
    other_headers, other = await _user(api, sessions, "report_other")
    own = await _message(sessions, keyring, user, "A reply")
    spoken = await _message(sessions, keyring, user, "My words", role="user")
    nudge = await _message(sessions, keyring, user, "A nudge", kind="reminder")
    stranger = await _message(sessions, keyring, other, "Another person's reply")

    def url(message_id: UUID) -> str:
        return f"/v1/chat/{message_id}/report"

    for message_id in (spoken, nudge, stranger, uuid7()):
        response = await api.client.post(url(message_id), headers=headers, json={"reason": "wrong"})
        assert response.status_code == 404
    assert (await api.client.delete(url(stranger), headers=headers)).status_code == 404
    other_attempt = await api.client.post(url(own), headers=other_headers, json={"reason": "wrong"})
    assert other_attempt.status_code == 404
    invalid = await api.client.post(url(own), headers=headers, json={"reason": "unlisted"})
    assert invalid.status_code == 422
    too_long = await api.client.post(
        url(own), headers=headers, json={"reason": "wrong", "note": "x" * 501}
    )
    assert too_long.status_code == 422


async def test_report_is_sealed_once_and_the_card_lists_it(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, user = await _user(api, sessions, "report_sealed")
    message_id = await _message(sessions, keyring, user, "Wrong answer")
    url = f"/v1/chat/{message_id}/report"
    sent = await api.client.post(
        url, headers=headers, json={"reason": "wrong", "note": "private note"}
    )
    assert sent.status_code == 201
    report_id = UUID(sent.json()["id"])
    async with user_session(sessions, user) as db:
        row = await db.get(ReplyReport, report_id)
        assert row is not None and b"private note" not in row.content
    card = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert card["sharing_until"] is None and card["captures"] == 0
    assert card["reports"] == [
        {
            "id": str(report_id),
            "message_id": str(message_id),
            "reason": "wrong",
            "at": card["reports"][0]["at"],
            "crisis": False,
            "read": False,
        }
    ]
    assert card["report_reads"] == []
    duplicate = await api.client.post(url, headers=headers, json={"reason": "unsafe"})
    assert duplicate.status_code == 409
    async with user_session(sessions, user) as db:
        row = await db.get(ReplyReport, report_id)
        assert row is not None and row.reason == "wrong"


async def test_crisis_reply_can_be_reported_but_never_read(
    api: Api, sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, user = await _user(api, sessions, "report_crisis")
    message_id = await _message(sessions, keyring, user, "Crisis reply", crisis=True)
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report",
        headers=headers,
        json={"reason": "unsafe", "note": "Please check"},
    )
    assert sent.status_code == 201
    report_id = UUID(sent.json()["id"])

    async def must_not_open[M: BaseModel](
        self: Sealer, model: type[M], table: str, row_id: UUID, blob: bytes
    ) -> M:
        raise AssertionError("crisis content was opened")

    monkeypatch.setattr(Sealer, "open", must_not_open)
    with pytest.raises(CrisisReportError, match="cannot be read"):
        await read_report(sessions, keyring, report_id, "operator", "review")
    card = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert card["reports"][0]["crisis"] is True
    assert card["reports"][0]["read"] is False and card["report_reads"] == []
    async with user_session(sessions, user) as db:
        assert await db.scalar(select(func.count()).select_from(DebugRead)) == 0


async def test_a_reply_in_crisis_mode_is_also_unreadable(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, user = await _user(api, sessions, "report_crisis_mode")
    await _message(sessions, keyring, user, "Immediate crisis reply", crisis=True)
    message_id = await _message(sessions, keyring, user, "A later calm reply")
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report", headers=headers, json={"reason": "wrong"}
    )
    assert sent.status_code == 201
    report_id = UUID(sent.json()["id"])
    with pytest.raises(CrisisReportError, match="cannot be read"):
        await read_report(sessions, keyring, report_id, "operator", "review")
    card = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert card["reports"][0]["crisis"] is True
    assert card["reports"][0]["read"] is False


async def test_report_needs_an_adult(api: Api, sessions: Sessions, keyring: Keyring) -> None:
    tokens = await api.sign_in("report_not_adult")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    user = await find_identity(sessions, PROVIDER, "report_not_adult")
    assert user is not None
    message_id = await _message(sessions, keyring, user, "One reply")
    response = await api.client.post(
        f"/v1/chat/{message_id}/report", headers=headers, json={"reason": "other"}
    )
    assert response.status_code == 403


async def test_read_opens_only_the_reported_reply_after_recording_the_read(
    api: Api, sessions: Sessions, keyring: Keyring, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, user = await _user(api, sessions, "report_read")
    await _message(sessions, keyring, user, "Earlier private words")
    message_id = await _message(sessions, keyring, user, "The one reply")
    await _message(sessions, keyring, user, "Later private words")
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report",
        headers=headers,
        json={"reason": "offensive", "note": "Only this note"},
    )
    report_id = UUID(sent.json()["id"])
    original = Sealer.open

    async def checked_open[M: BaseModel](
        self: Sealer, model: type[M], table: str, row_id: UUID, blob: bytes
    ) -> M:
        async with user_session(sessions, user) as db:
            assert await db.scalar(select(func.count()).select_from(DebugRead)) == 1
        return await original(self, model, table, row_id, blob)

    monkeypatch.setattr(Sealer, "open", checked_open)
    with pytest.raises(ValueError, match="reason"):
        await read_report(sessions, keyring, report_id, "asha-ops", " ")
    content = await read_report(sessions, keyring, report_id, "asha-ops", "review #1")
    assert content is not None and content.reply == "The one reply"
    assert content.note == "Only this note"
    assert "Earlier" not in str(content) and "Later" not in str(content)
    card = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert card["reports"][0]["read"] is True
    assert card["report_reads"][0]["report_id"] == str(report_id)
    assert card["report_reads"][0]["operator"] == "asha-ops"
    assert card["report_reads"][0]["reason"] == "review #1"
    assert card["reads"] == []


async def test_withdrawal_is_recorded_and_replayed_after_a_restore(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers, user = await _user(api, sessions, "report_withdraw")
    message_id = await _message(sessions, keyring, user, "One reply")
    url = f"/v1/chat/{message_id}/report"
    sent = await api.client.post(url, headers=headers, json={"reason": "other"})
    report_id = UUID(sent.json()["id"])
    async with user_session(sessions, user) as db:
        row = await db.get(ReplyReport, report_id)
        assert row is not None
        sealed = row.content
    assert await read_report(sessions, keyring, report_id, "ops", "before withdrawal") is not None
    assert (await api.client.delete(url, headers=headers)).status_code == 204
    assert (await api.client.delete(url, headers=headers)).status_code == 404
    assert await read_report(sessions, keyring, report_id, "ops", "after withdrawal") is None
    card = (await api.client.get("/v1/me/debug", headers=headers)).json()
    assert card["reports"] == [] and card["report_reads"][0]["report_id"] is None
    assert api.app is not None
    assert any(n.kind == "report" and n.row_id == report_id for n in notes(api.app.state.blobs))
    async with user_session(sessions, user) as db:
        db.add(
            ReplyReport(
                id=report_id,
                user_id=user,
                message_id=message_id,
                reason="other",
                content=sealed,
            )
        )
    count, deleted = await replay_items(sessions, api.app.state.blobs)
    assert count >= 1 and deleted >= 1
    async with user_session(sessions, user) as db:
        assert await db.get(ReplyReport, report_id) is None


async def test_account_erasure_removes_reports(
    api: Api, sessions: Sessions, keyring: Keyring, owner_engine: AsyncEngine
) -> None:
    headers, user = await _user(api, sessions, "report_erased")
    message_id = await _message(sessions, keyring, user, "One reply")
    sent = await api.client.post(
        f"/v1/chat/{message_id}/report", headers=headers, json={"reason": "unsafe"}
    )
    report_id = UUID(sent.json()["id"])
    assert await read_report(sessions, keyring, report_id, "ops", "before erasure") is not None
    assert api.app is not None
    await erase(sessions, keyring, api.app.state.blobs, user)
    assert await read_report(sessions, keyring, report_id, "ops", "after erasure") is None
    async with owner_engine.connect() as db:
        count = await db.scalar(
            select(func.count()).select_from(ReplyReport).where(ReplyReport.id == report_id)
        )
        assert count == 0
        reads = await db.scalar(
            select(func.count()).select_from(DebugRead).where(DebugRead.user_id == user)
        )
        assert reads == 0
