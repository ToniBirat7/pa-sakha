from uuid import UUID

import httpx2
from api_harness import Api
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import remember
from pa_sakha_core.questions import ask_tool

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
OPTIONS = ["The dentist on Tuesday", "The review with Prakash"]


async def _ask(sessions: Sessions, keyring: Keyring, user: UUID, question: str) -> None:
    tool = ask_tool(sessions, keyring, user)
    guard = Guard([tool], sessions, keyring, user, Session(tools=frozenset({"ask_user"})))
    asked = await guard.call(
        "ask_user", {"header": "Which meeting", "question": question, "options": OPTIONS}
    )
    assert asked.status == "executed"


async def test_a_question_card_is_answered_into_the_conversation(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_asked")
    user = await find_identity(sessions, PROVIDER, "user_asked")
    assert user is not None
    await _ask(sessions, keyring, user, "Which meeting should I move?")
    await _ask(sessions, keyring, user, "And which one should I cancel?")

    move, cancel = (await api.client.get("/v1/questions", headers=headers)).json()
    assert move["question"] == "Which meeting should I move?" and move["options"] == OPTIONS
    assert (move["header"], move["multi"], move["tainted"]) == ("Which meeting", False, False)
    stranger = await api.adult("user_not_asked")
    assert (await api.client.get("/v1/questions", headers=stranger)).json() == []

    async def send(who: dict[str, str], answers: list[dict[str, object]]) -> httpx2.Response:
        body = {"answers": answers, "timezone": KTM}
        return await api.client.post("/v1/questions/answers", headers=who, json=body)

    wrong = await send(headers, [{"id": move["id"], "chosen": ["Thursday lunch"]}])
    assert (wrong.status_code, wrong.json()["detail"]) == (422, "not one of the answers offered")
    theirs = await send(stranger, [{"id": move["id"], "chosen": [OPTIONS[0]]}])
    assert theirs.json() == {"turn": None}  # someone else's card is not theirs to answer
    assert len((await api.client.get("/v1/questions", headers=headers)).json()) == 2

    done = await send(
        headers,
        [{"id": move["id"], "chosen": [OPTIONS[1]]}, {"id": cancel["id"], "skip": True}],
    )
    assert done.status_code == 200, done.text
    # No provider keys in tests: the turn is held, and the answer is in the conversation.
    assert done.json()["turn"]["held"]
    assert (await api.client.get("/v1/questions", headers=headers)).json() == []
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert messages[0]["role"] == "user"
    assert messages[0]["text"] == "Q: Which meeting should I move?\nA: The review with Prakash"
    again = await send(headers, [{"id": move["id"], "chosen": [OPTIONS[0]]}])
    assert again.json() == {"turn": None}  # answered once


async def test_answers_are_validated(api: Api) -> None:
    headers = await api.adult("user_asked_badly")
    none = await api.client.post(
        "/v1/questions/answers", headers=headers, json={"answers": [], "timezone": KTM}
    )
    zone = await api.client.post(
        "/v1/questions/answers",
        headers=headers,
        json={"answers": [{"id": str(UUID(int=1)), "skip": True}], "timezone": "Nowhere/Land"},
    )
    assert (none.status_code, zone.status_code) == (422, 422)


async def test_the_inbox_lists_everything_that_waits_for_the_person(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_inbox")
    empty = (await api.client.get("/v1/inbox", headers=headers)).json()
    assert empty == {"questions": [], "approvals": [], "to_confirm": []}
    user = await find_identity(sessions, PROVIDER, "user_inbox")
    assert user is not None
    await _ask(sessions, keyring, user, "Which meeting should I move?")
    tools = user_tools(sessions, keyring, user, KTM)
    guard = Guard(tools, sessions, keyring, user, Session(tools=frozenset(t.name for t in tools)))
    async with user_session(sessions, user) as db:
        content = FactContent(subject="me", predicate="may prefer", value="mornings")
        guess = Candidate(kind="revealed_pref", content=content, trust="inferred", confidence=0.5)
        fact = await remember(db, keyring, user, guess, actor="system")
    assert (await guard.call("forget_fact", {"fact_id": str(fact.fact_id)})).status == "pending"

    inbox = (await api.client.get("/v1/inbox", headers=headers)).json()
    assert [q["header"] for q in inbox["questions"]] == ["Which meeting"]
    assert [a["tool"] for a in inbox["approvals"]] == ["forget_fact"]
    assert [(f["predicate"], f["status"]) for f in inbox["to_confirm"]] == [
        ("may prefer", "pending")
    ]
    stranger = await api.adult("user_not_inbox")
    assert (await api.client.get("/v1/inbox", headers=stranger)).json() == empty
