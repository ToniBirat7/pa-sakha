"""Tell the team (ADR 0039): a note from Settings, for people, sealed and capped."""

from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.models import TeamNote
from pa_sakha_core.db.session import user_session
from pa_sakha_core.feedback import MAX_CHARS, PER_DAY

FEEDBACK = "/v1/me/feedback"


async def test_a_note_is_kept_sealed_and_capped(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    headers = await api.adult("user_notes")
    sent = await api.client.post(FEEDBACK, headers=headers, json={"text": "The plan came twice"})
    assert sent.status_code == 204
    user = await find_identity(sessions, PROVIDER, "user_notes")
    assert user is not None
    async with user_session(sessions, user) as db:
        (note,) = await db.scalars(select(TeamNote).where(TeamNote.user_id == user))
        assert b"The plan came twice" not in note.content
        assert note.read_at is None

    for words in ("", "x" * (MAX_CHARS + 1)):
        refused = await api.client.post(FEEDBACK, headers=headers, json={"text": words})
        assert refused.status_code == 422
    blank = await api.client.post(FEEDBACK, headers=headers, json={"text": "   "})
    assert (blank.status_code, blank.json()["detail"]) == (422, "empty_note")

    for _ in range(PER_DAY - 1):
        assert (await api.client.post(FEEDBACK, headers=headers, json={"text": "more"})).is_success
    over = await api.client.post(FEEDBACK, headers=headers, json={"text": "one more"})
    assert (over.status_code, over.json()["detail"]) == (429, "too_many_notes")


async def test_a_note_waits_for_the_18_plus_and_the_notice(api: Api) -> None:
    tokens = await api.sign_in("user_notes_before_gate")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    refused = await api.client.post(FEEDBACK, headers=headers, json={"text": "hello"})
    assert refused.status_code == 403
