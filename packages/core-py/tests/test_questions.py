from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.guard import Guard
from pa_sakha_core.agent.policy import Session
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import AuditEntry, Question
from pa_sakha_core.db.session import user_session
from pa_sakha_core.questions import (
    AREA_ASK_AGAIN,
    AREA_QUESTIONS,
    MAX_OPEN,
    QUESTION_TTL,
    Answer,
    AnswerError,
    Said,
    ask_about_area,
    ask_tool,
    asks_for_a_secret,
    one_question,
    open_questions,
    questions_in,
    settle,
)

Sessions = async_sessionmaker[AsyncSession]
NOW = datetime(2026, 10, 1, 6, 0, tzinfo=UTC)
WHICH = {
    "header": "Which meeting",
    "question": "Which meeting should I move?",
    "options": ["The dentist on Tuesday", "The review with Prakash"],
}


def _guard(sessions: Sessions, keyring: Keyring, user: UUID, **session: Any) -> Guard:
    tool = ask_tool(sessions, keyring, user, tainted=lambda: guard.session.tainted, now=NOW)
    turn = Session(tools=frozenset({"ask_user"}), **session)
    guard = Guard([tool], sessions, keyring, user, turn)
    return guard


async def _open(sessions: Sessions, keyring: Keyring, user: UUID) -> list[Any]:
    async with user_session(sessions, user) as db:
        return await open_questions(db, keyring, user, now=NOW)


def test_the_schema_is_pinned(sessions: Sessions, keyring: Keyring) -> None:
    # A changed schema or tier must be a reviewed change, like the tools in test_agent_safety.
    assert ask_tool(sessions, keyring, UUID(int=1)).schema_hash == "8c341453796a5afb"


async def test_a_question_waits_and_is_answered_once(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    guard = _guard(sessions, keyring, user)
    asked = await guard.call("ask_user", WHICH)
    assert asked.status == "executed" and asked.approval_id is None
    assert guard.session.side_effects == 0  # asking is not an action
    (card,) = await _open(sessions, keyring, user)
    assert (card.header, card.options, card.multi, card.tainted) == (
        "Which meeting", WHICH["options"], False, False,
    )  # fmt: skip
    assert card.expires_at == NOW + QUESTION_TTL
    async with user_session(sessions, user) as db:
        (row,) = await db.scalars(select(Question))
        assert b"dentist" not in row.content  # sealed
        assert [a.outcome for a in await db.scalars(select(AuditEntry))] == ["executed"]

    answer = Answer(card.id, chosen=("The review with Prakash",))
    async with user_session(sessions, user) as db:
        said = await settle(db, keyring, user, [answer], now=NOW)
    assert said == Said("Q: Which meeting should I move?\nA: The review with Prakash", False)
    assert await _open(sessions, keyring, user) == []
    async with user_session(sessions, user) as db:  # a second device sends the same answer
        assert await settle(db, keyring, user, [answer], now=NOW) is None
        (row,) = await db.scalars(select(Question))
        assert (row.status, row.answered_at) == ("answered", NOW)


async def test_answers_must_fit_the_question(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    guard = _guard(sessions, keyring, user)
    await guard.call("ask_user", WHICH)
    days = {"header": "Days", "question": "Which days suit?", "options": ["Mon", "Thu", "Sat"]}
    await _guard(sessions, keyring, user).call("ask_user", {**days, "multi": True})
    one, many = await _open(sessions, keyring, user)
    for bad in (
        Answer(one.id, chosen=("Thursday lunch",)),  # not offered
        Answer(one.id),  # nothing said
        Answer(one.id, chosen=tuple(WHICH["options"])),  # two for a single answer
        Answer(one.id, chosen=(WHICH["options"][0],), other="or neither"),
    ):
        async with user_session(sessions, user) as db:
            with pytest.raises(AnswerError):
                await settle(db, keyring, user, [Answer(many.id, chosen=("Mon",)), bad], now=NOW)
    assert len(await _open(sessions, keyring, user)) == 2  # nothing written by a bad batch

    async with user_session(sessions, user) as db:
        said = await settle(
            db,
            keyring,
            user,
            [
                Answer(one.id, other="  Neither, the call with Aama  "),
                Answer(many.id, chosen=("Mon", "Sat", "Mon"), other="Friday evening"),
            ],
            now=NOW,
        )
    assert said is not None and said.text == (
        "Q: Which meeting should I move?\nA: Neither, the call with Aama\n\n"
        "Q: Which days suit?\nA: Mon, Sat, Friday evening"
    )
    assert said.own_words  # written answers are read into memory; tapped ones are not


async def test_skipped_and_expired_questions_say_nothing(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    guard = _guard(sessions, keyring, user)
    await guard.call("ask_user", WHICH)
    (card,) = await _open(sessions, keyring, user)
    late = NOW + QUESTION_TTL + timedelta(minutes=1)
    async with user_session(sessions, user) as db:
        assert await open_questions(db, keyring, user, now=late) == []
        answer = Answer(card.id, chosen=(WHICH["options"][0],))
        assert await settle(db, keyring, user, [answer], now=late) is None
        assert await settle(db, keyring, user, [Answer(card.id, skip=True)], now=NOW) is None
        (row,) = await db.scalars(select(Question))
        assert row.status == "skipped"


async def test_what_is_never_asked(sessions: Sessions, keyring: Keyring) -> None:
    user = await create_account(sessions, keyring)
    guard = _guard(sessions, keyring, user)
    secret = {**WHICH, "question": "What is your eSewa password?"}
    refused = await guard.call("ask_user", secret)
    assert (refused.status, refused.reason) == (
        "denied", "Sakha never asks for a password, a PIN or a code",
    )  # fmt: skip
    same = await guard.call("ask_user", {**WHICH, "options": ["Tuesday", " tuesday "]})
    assert same.reason == "the answers offered must differ"
    assert (await guard.call("ask_user", {**WHICH, "options": ["Only one"]})).status == "denied"

    assert (await guard.call("ask_user", WHICH)).status == "executed"
    guard = _guard(sessions, keyring, user)
    again = await guard.call("ask_user", {**WHICH, "question": "which meeting should I move"})
    assert again.reason == "that question is already waiting for the user"
    for n in range(1, MAX_OPEN):  # each in a turn of its own
        turn = _guard(sessions, keyring, user)
        await turn.call("ask_user", {**WHICH, "question": f"Which one, number {n}?"})
    guard = _guard(sessions, keyring, user)
    full = await guard.call("ask_user", {**WHICH, "question": "And one more?"})
    assert full.status == "denied" and "ask no more" in full.reason
    assert len(await _open(sessions, keyring, user)) == MAX_OPEN

    crisis = _guard(sessions, keyring, user, crisis=True)
    assert (await crisis.call("ask_user", WHICH)).reason == "crisis mode: actions are paused"


def test_a_reply_puts_one_question_in_prose_and_none_already_put() -> None:
    """Report 53 section 7, build 3: the one-question rule held only cards, so "which topic"
    was asked three times in prose. A reply keeps its first question in prose and loses the
    rest, and a question already put (in earlier prose, or a card since settled) is cut; the
    count is of what was found. Applied to a streamed prefix it is a prefix of the whole."""
    reply = "Okay. Which topic first? And when do you want it?\nAlso, what about rent?"
    assert questions_in(reply) == [
        "Which topic first?", "And when do you want it?", "Also, what about rent?",
    ]  # fmt: skip
    assert one_question(reply, []) == ("Okay. Which topic first?\n", 3)
    assert one_question(reply, ["which topic first"]) == ("Okay. And when do you want it?\n", 3)
    assert one_question("कुन विषय पहिले? घर कि काम?", []) == ("कुन विषय पहिले?", 2)
    assert one_question("Done. Anything else", []) == ("Done. Anything else", 0)
    put = ["Which topic first?"]
    assert one_question("Which topic first?\n\nTell me and I will plan.", put) == (
        "Tell me and I will plan.", 1,
    )  # fmt: skip
    whole = "Okay. Which topic first? Home or work? Tell me and I plan"
    final, _ = one_question(whole, [])
    assert final == "Okay. Which topic first? Tell me and I plan"
    shown = ""
    for n in range(len(whole) + 1):
        now, _ = one_question(whole[:n], [], streaming=True)
        assert final.startswith(now) and now.startswith(shown)  # only ever grows
        shown = now
    assert shown == "Okay. Which topic first?"  # the unfinished sentence waits for its mark


async def test_a_settled_question_is_not_asked_again_for_three_days(
    sessions: Sessions, keyring: Keyring
) -> None:
    # The founder's live test of 2026-11-07: "which topic" was asked three times, each after
    # an answer; the re-ask check held only a question still waiting.
    user = await create_account(sessions, keyring)
    await _guard(sessions, keyring, user).call("ask_user", WHICH)
    topic = {"header": "Topic", "question": "Which topic first?", "options": ["Home", "Work"]}
    await _guard(sessions, keyring, user).call("ask_user", topic)
    which, first = await _open(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        await settle(
            db, keyring, user,
            [Answer(which.id, chosen=(WHICH["options"][0],)), Answer(first.id, skip=True)],
            now=NOW,
        )  # fmt: skip
    again = await _guard(sessions, keyring, user).call(
        "ask_user", {**WHICH, "question": "which meeting should I move"}
    )
    assert again.reason == "the user already answered that question: use the answer"
    skipped = await _guard(sessions, keyring, user).call("ask_user", topic)
    assert skipped.reason == "the user skipped that question: go on with what you have"
    assert await _open(sessions, keyring, user) == []

    later = NOW + QUESTION_TTL + timedelta(minutes=1)
    tool = ask_tool(sessions, keyring, user, now=later)
    guard = Guard([tool], sessions, keyring, user, Session(tools=frozenset({"ask_user"})))
    assert (await guard.call("ask_user", topic)).status == "executed"


async def test_a_question_after_someone_elses_words_says_so(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    guard = _guard(sessions, keyring, user, tainted=True)
    assert (await guard.call("ask_user", WHICH)).status == "executed"
    (card,) = await _open(sessions, keyring, user)
    assert card.tainted
    refused = await guard.call("ask_user", {**WHICH, "question": "And which day?"})
    assert refused.reason == "one question a turn: wait for the user's answer"
    async with user_session(sessions, user) as db:
        said = await settle(db, keyring, user, [Answer(card.id, other="Neither")], now=NOW)
    assert said is not None and said.tainted  # even in their own words: the question was steered


@pytest.mark.parametrize(
    "text",
    ["Your bank PIN?", "Send me the OTP", "पासवर्ड के हो?", "the verification code you got"],
)
def test_secrets_are_recognised(text: str) -> None:
    assert asks_for_a_secret(text)


def test_ordinary_questions_are_not_secrets() -> None:
    assert not asks_for_a_secret("Which meeting should I move, the pinned one or the spin class?")


async def _area(
    sessions: Sessions, keyring: Keyring, user: UUID, told: dict[str, int], at: datetime = NOW
) -> str | None:
    """Ask about one empty life area; the area asked about, or None when nothing was asked."""
    async with user_session(sessions, user) as db:
        asked = await ask_about_area(db, keyring, user, told, now=at)
        return None if asked is None else (await db.get_one(Question, asked)).area


async def test_an_empty_life_area_is_asked_about_one_card_at_a_time(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    # A fact not yet filed under an area may belong to any of them: nothing is asked.
    assert await _area(sessions, keyring, user, {"onboarding": 2}) is None
    assert await _area(sessions, keyring, user, {"other": 1}) == "work"
    (card,) = await _open(sessions, keyring, user)
    assert (card.header, card.multi, card.tainted) == ("Your work", False, False)
    assert card.options == list(AREA_QUESTIONS["work"]["English"].options)
    async with user_session(sessions, user) as db:
        (row,) = await db.scalars(select(Question))
        assert b"work like" not in row.content  # the words are sealed; only the area is not
    # An area whose card waits is not asked about twice, and three cards are the most.
    assert await _area(sessions, keyring, user, {}) == "home"
    assert await _area(sessions, keyring, user, {}) == "relationships"
    assert await _area(sessions, keyring, user, {}) is None
    work, home, _ = await _open(sessions, keyring, user)
    async with user_session(sessions, user) as db:
        answers = [Answer(work.id, skip=True), Answer(home.id, chosen=("Alone",))]
        said = await settle(db, keyring, user, answers, now=NOW)
    assert said == Said("Q: Who do you live with?\nA: Alone", False)

    # Skipped or answered, an area is not asked about again, even while memory holds nothing.
    later = NOW + timedelta(days=1)
    assert await _area(sessions, keyring, user, {}, later) == "learning"
    assert await _area(sessions, keyring, user, {}, later) == "interests"
    # A card that ran out unseen is asked again, but not for a month.
    assert await _area(sessions, keyring, user, {}, NOW + timedelta(days=10)) is None
    much_later = NOW + AREA_ASK_AGAIN + timedelta(hours=1)
    assert await _area(sessions, keyring, user, {}, much_later) == "relationships"


async def test_health_money_and_faith_are_never_asked_about_by_a_card(
    sessions: Sessions, keyring: Keyring
) -> None:
    assert not {"health", "money", "community"} & set(AREA_QUESTIONS)
    user = await create_account(sessions, keyring)
    told = dict.fromkeys(AREA_QUESTIONS, 1)  # health, money and faith are empty
    assert await _area(sessions, keyring, user, told) is None
    # An area memory holds something about is passed over for the next empty one.
    assert await _area(sessions, keyring, user, {"work": 3, "home": 1}) == "relationships"
    assert len(await _open(sessions, keyring, user)) == 1


async def test_a_life_area_card_is_in_the_way_the_person_writes(
    sessions: Sessions, keyring: Keyring
) -> None:
    # Every card is written all three ways, with as many answers each way (A-59).
    for cards in AREA_QUESTIONS.values():
        assert set(cards) == {"English", "Devanagari", "romanised"}
        assert len({(len(c.options), c.multi) for c in cards.values()}) == 1
        assert all(2 <= len(c.options) <= 4 for c in cards.values())
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        await ask_about_area(db, keyring, user, {}, language="Devanagari", now=NOW)
        await ask_about_area(db, keyring, user, {}, language="romanised", now=NOW)
        await ask_about_area(db, keyring, user, {}, language="Klingon", now=NOW)
    work, home, people = await _open(sessions, keyring, user)
    assert (work.header, work.question) == ("तपाईँको काम", "अहिले तपाईँको काम कस्तो छ?")
    assert (home.header, home.options[0]) == ("Tapaiko basai", "Eklai")
    assert people.header == "Your people" and people.multi  # an unknown way: English


def test_a_numbered_list_of_questions_keeps_the_first_and_leaves_no_number_behind() -> None:
    reply = (
        "Let's start with these:\n\n1. What kind of work do you do?\n2. Who do you work with?"
        "\n3. What takes most of your week?"
    )
    kept, found = one_question(reply, ())
    assert found == 3
    assert kept.rstrip() == "Let's start with these:\n\n1. What kind of work do you do?"
    assert questions_in(reply) == [
        "What kind of work do you do?",
        "Who do you work with?",
        "What takes most of your week?",
    ]
    # Streamed, a number whose question has not come yet is held back, so nothing shown is cut.
    partial = "1. What kind of work do you do?\n2."
    shown, _ = one_question(partial, (), streaming=True)
    assert shown == "1. What kind of work do you do?\n"
    # A question already put is still found behind its number.
    again, _ = one_question(
        "1. What kind of work do you do?\nTell me more.", ["What kind of work do you do?"]
    )
    assert again == "Tell me more."
    deva, _ = one_question("मेरो प्रश्न:\n१. तपाईं के काम गर्नुहुन्छ?\n२. कहाँ?", ())
    assert deva.rstrip() == "मेरो प्रश्न:\n१. तपाईं के काम गर्नुहुन्छ?"


def test_a_decimal_and_a_number_inside_a_line_are_no_list_numbers() -> None:
    """The review of 2026-11-08."""
    assert questions_in("2.5 hours on 5 Oct? Is that right?") == [
        "2.5 hours on 5 Oct?",
        "Is that right?",
    ]
    kept, _ = one_question("Which one? 2. Eat well.", ())
    assert kept == "Which one? 2. Eat well."
    kept, _ = one_question("Is it Rs 1.5 lakh? Or 2 lakh?", ())
    assert kept == "Is it Rs 1.5 lakh?"
