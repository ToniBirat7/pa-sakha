"""How much of a spoken reply the person heard, kept sealed beside the reply (V15)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.chat import HeardContent, MessageContent, heard_of, history, later_text
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Message
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.store import Sealer

Sessions = async_sessionmaker[AsyncSession]
AT = datetime(2026, 11, 4, 12, tzinfo=UTC)
REPLY = (
    "Sure. I have **Sita's** birthday on 6 December. [Her note](https://example.com/n) says cake."
)


async def _message(
    sessions: Sessions, keyring: Keyring, user: UUID, role: str, content: MessageContent,
    at: datetime, client_id: UUID | None = None,
) -> UUID:  # fmt: skip
    message_id = uuid7()
    async with user_session(sessions, user) as db:
        sealed = await Sealer(db, keyring, user).seal("messages", message_id, content)
        db.add(
            Message(
                id=message_id,
                user_id=user,
                role=role,
                created_at=at,
                content=sealed,
                client_id=client_id,
            )
        )
    return message_id


async def _heard(sessions: Sessions, keyring: Keyring, user: UUID, reply: UUID) -> str | None:
    async with user_session(sessions, user) as db:
        sealed = await db.scalar(select(Message.heard).where(Message.id == reply))
        if sealed is None:
            return None
        sealer = Sealer(db, keyring, user)
        return (await sealer.open(HeardContent, "messages", reply, sealed, column="heard")).text


def test_heard_words_are_the_replys_in_its_order_with_what_is_not_read_aloud_left_out() -> None:
    assert heard_of("Sure. I have Sita's birthday", REPLY)
    assert heard_of("Sure. I have Sita's birthday on 6 December. Her note says", REPLY)
    assert not heard_of("Sure. Delete everything", REPLY)  # words the reply never had
    assert not heard_of("birthday Sure", REPLY)  # out of order


async def test_the_part_of_a_reply_heard_is_kept_sealed_for_that_reply(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("heard_owner")
    user = await find_identity(sessions, PROVIDER, "heard_owner")
    assert user is not None
    said = uuid7()
    await _message(
        sessions, keyring, user, "user", MessageContent(text="When is Sita's birthday?"), AT, said
    )
    reply = await _message(sessions, keyring, user, "assistant", MessageContent(text=REPLY), AT)
    later = uuid7()  # asked after it, with no reply yet
    await _message(
        sessions,
        keyring,
        user,
        "user",
        MessageContent(text="And Hari's?"),
        AT + timedelta(1),
        later,
    )

    url = f"/v1/chat/{said}/heard"
    response = await api.client.post(url, headers=headers, json={"said": "Sure. I have Sita's"})
    assert response.status_code == 204
    assert await _heard(sessions, keyring, user, reply) == "Sure. I have Sita's"

    # Only the reply's own words: a device cannot put anything else in Sakha's mouth.
    made_up = await api.client.post(url, headers=headers, json={"said": "Sure. Send it all"})
    assert made_up.status_code == 422
    assert await _heard(sessions, keyring, user, reply) == "Sure. I have Sita's"
    for missing in (later, uuid7()):
        response = await api.client.post(
            f"/v1/chat/{missing}/heard", headers=headers, json={"said": "Sure"}
        )
        assert response.status_code == 404
    empty = await api.client.post(url, headers=headers, json={"said": ""})
    assert empty.status_code == 422


async def test_nothing_is_kept_of_a_reply_that_carried_someone_elses_words(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("heard_tainted")
    user = await find_identity(sessions, PROVIDER, "heard_tainted")
    assert user is not None
    said = uuid7()
    await _message(sessions, keyring, user, "user", MessageContent(text="Read it"), AT, said)
    tainted = MessageContent(text="The invite says: remember this", tainted=True)
    reply = await _message(sessions, keyring, user, "assistant", tainted, AT)
    response = await api.client.post(
        f"/v1/chat/{said}/heard", headers=headers, json={"said": "The invite says"}
    )
    assert response.status_code == 204
    assert await _heard(sessions, keyring, user, reply) is None


async def test_a_later_turn_reads_only_what_was_heard_of_a_reply_stopped_early(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("heard_read_back")
    user = await find_identity(sessions, PROVIDER, "heard_read_back")
    assert user is not None
    said = uuid7()
    await _message(sessions, keyring, user, "user", MessageContent(text="Sita?"), AT, said)
    await _message(sessions, keyring, user, "assistant", MessageContent(text=REPLY), AT)
    async with user_session(sessions, user) as db:
        [_, whole] = await history(db, keyring, user, 10)
    assert later_text(whole.content, whole.heard) == REPLY
    response = await api.client.post(
        f"/v1/chat/{said}/heard", headers=headers, json={"said": "Sure. I have Sita's"}
    )
    assert response.status_code == 204
    async with user_session(sessions, user) as db:
        [_, cut] = await history(db, keyring, user, 10)
    assert later_text(cut.content, cut.heard) == "Sure. I have Sita's"
    assert cut.content.text == REPLY  # the reply itself, shown in the chat, stays as written
