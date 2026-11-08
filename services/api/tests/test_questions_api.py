from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx2
from api_harness import Api
from sqlalchemy import text as sql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.agent.tools import user_tools
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import MissingApiKeyError, Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import remember
from pa_sakha_core.questions import ask_tool
from pa_sakha_core.rituals import run_ritual
from pa_sakha_core.settings import Settings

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

    # A tapped answer is the conversation, not something to read into memory (the founder's
    # live test of 2026-11-07 stored "chose home as the topic"); written words are read.
    await _ask(sessions, keyring, user, "And which one should I keep?")
    (keep,) = (await api.client.get("/v1/questions", headers=headers)).json()
    written = await send(headers, [{"id": keep["id"], "other": "Neither, the call with Aama"}])
    assert written.status_code == 200, written.text
    async with user_session(sessions, user) as db:
        unread = (await db.execute(
            sql("SELECT to_read FROM messages WHERE role = 'user' ORDER BY id")
        )).scalars().all()  # fmt: skip
    assert unread == [False, True]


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


async def test_not_now_puts_a_card_off_until_the_next_ritual_then_the_weekly_review(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    """A-60: each card leaves the inbox when put off; the second time it waits for the weekly
    review. A-63: a question put off is still open, so it still counts."""
    headers = await api.adult("user_not_now")
    user = await find_identity(sessions, PROVIDER, "user_not_now")
    assert user is not None
    await _ask(sessions, keyring, user, "Which meeting should I move?")
    async with user_session(sessions, user) as db:
        content = FactContent(subject="me", predicate="may prefer", value="mornings")
        guess = Candidate(kind="revealed_pref", content=content, trust="inferred", confidence=0.5)
        await remember(db, keyring, user, guess, actor="system")
    inbox = (await api.client.get("/v1/inbox", headers=headers)).json()
    question, fact = inbox["questions"][0]["id"], inbox["to_confirm"][0]["id"]

    async def later(kind: str, card: str, who: dict[str, str] = headers) -> httpx2.Response:
        return await api.client.post(
            "/v1/inbox/later", headers=who, json={"kind": kind, "id": card}
        )

    stranger = await api.adult("user_not_now_stranger")
    assert (await later("fact", fact, stranger)).status_code == 404
    first = datetime.fromisoformat((await later("question", question)).json()["until"])
    assert first > datetime.now(UTC)
    assert (await later("fact", fact)).status_code == 200
    assert (await later("fact", fact)).status_code == 404  # already put off
    assert (await api.client.get("/v1/inbox", headers=headers)).json() == {
        "questions": [], "approvals": [], "to_confirm": []
    }  # fmt: skip
    asked = (await api.client.get("/v1/questions", headers=headers)).json()
    assert [q["id"] for q in asked] == [question]

    async with user_session(sessions, user) as db:
        await db.execute(sql("UPDATE deferrals SET until = now() - interval '1 minute'"))
    inbox = (await api.client.get("/v1/inbox", headers=headers)).json()
    assert (len(inbox["questions"]), len(inbox["to_confirm"])) == (1, 1)
    again = datetime.fromisoformat((await later("fact", fact)).json()["until"])
    assert again.astimezone(UTC).weekday() == 6  # no settings: Sunday evening, UTC


def _no_model(endpoint: Endpoint) -> Any:
    raise MissingApiKeyError(endpoint.provider)


async def test_the_morning_plan_asks_about_a_part_of_life_nobody_spoke_of(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_morning_card")
    body = {"timezone": KTM}
    assert (await api.client.put("/v1/me/settings", headers=headers, json=body)).status_code == 200
    user = await find_identity(sessions, PROVIDER, "user_morning_card")
    assert user is not None
    today = datetime.now(UTC).astimezone(ZoneInfo(KTM)).date()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, _no_model), sessions)
    assert await run_ritual(runtime, sessions, keyring, user, "morning", today)

    (card,) = (await api.client.get("/v1/questions", headers=headers)).json()
    assert (card["header"], card["tainted"]) == ("Your work", False)
    inbox = (await api.client.get("/v1/inbox", headers=headers)).json()
    assert [q["id"] for q in inbox["questions"]] == [card["id"]]
    answer = {"answers": [{"id": card["id"], "chosen": [card["options"][1]]}], "timezone": KTM}
    done = await api.client.post("/v1/questions/answers", headers=headers, json=answer)
    assert done.status_code == 200, done.text
    # The answer is the person's next message, so the turn it starts is what keeps it.
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    (said,) = [m["text"] for m in messages if m["role"] == "user"]
    assert said == f"Q: {card['question']}\nA: My own business or shop"
    assert (await api.client.get("/v1/questions", headers=headers)).json() == []


async def test_an_answer_past_the_cap_on_turns_leaves_its_card_open(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    """A card's answer is a turn: settled before the cap was checked, an answer the turn
    could not take closed its card with no message for the sweep to find."""
    headers = await api.adult("user_answering_at_the_cap")
    user = await find_identity(sessions, PROVIDER, "user_answering_at_the_cap")
    assert user is not None and api.app is not None
    await _ask(sessions, keyring, user, "Which meeting should I move?")
    (card,) = (await api.client.get("/v1/questions", headers=headers)).json()
    turns = api.app.state.turns
    turns._theirs[user] += 3  # pyright: ignore[reportPrivateUsage]
    try:
        body = {"answers": [{"id": card["id"], "chosen": [OPTIONS[0]]}], "timezone": KTM}
        busy = await api.client.post("/v1/questions/answers", headers=headers, json=body)
    finally:
        turns._theirs[user] -= 3  # pyright: ignore[reportPrivateUsage]
    assert busy.status_code == 429
    assert [c["id"] for c in (await api.client.get("/v1/questions", headers=headers)).json()] == [
        card["id"]
    ]
