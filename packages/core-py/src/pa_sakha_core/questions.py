"""What Sakha asks the person instead of guessing (ADR 0028, #117).

A question is a row of its own with the answers it offers, shown as a card on every client:
pick one (or several), or write something else. It is asked through the `ask_user` tool,
which the guard lets through without approval but never in crisis mode, never for a password
or a code, never twice in one turn and never while three are already waiting. An answer is
claimed once, whichever device sends it, and comes back into the conversation as the person's
next message, so the next turn works from what they said and not from a guess. A question
asked after the turn read someone else's words may have been steered by them: its card says
so, and the turn its answer starts is tainted too, so nothing is written from it unapproved.
"""

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.agent.policy import Tool
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, Question
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm import provenance
from pa_sakha_core.memory.gate import AREAS, FactContent
from pa_sakha_core.memory.store import Sealer, StoredFact, confirm
from pa_sakha_core.memory.text import normalize

QUESTION_TTL = timedelta(days=3)
MAX_OPEN = 3  # waiting at once; past it Sakha works with what it has or says it does not know
# Never asked for, whoever seems to want it: a card that collects one of these is how a planted
# instruction would steal it.
_SECRET = re.compile(
    r"pass\s?word|pass\s?code|passphrase|\botp\b|\bpin\b|\bcvv\b|\bcvc\b|one[- ]time code|"
    r"verification code|security code|card number|recovery (code|phrase)|seed phrase|"
    r"पासवर्ड|ओटीपी|पिन कोड|पिन नम्बर",
    re.IGNORECASE,
)


class AskUser(BaseModel):
    header: str = Field(max_length=24, description="Two or three words naming what is asked")
    question: str = Field(max_length=300, description="One question, in the user's language")
    options: list[str] = Field(
        min_length=2,
        max_length=4,
        description="Two to four distinct answers the user might give, in no order of "
        "preference; the card adds 'something else' by itself",
    )
    multi: bool = Field(default=False, description="True when several answers can hold at once")


class QuestionContent(BaseModel):
    """The sealed part of a question row."""

    header: str
    question: str
    options: list[str]
    multi: bool = False
    chosen: list[str] = []
    other: str | None = None
    # A card that asks whether facts are right: the fact behind each option, in order. Code
    # keeps the chosen ones as true when it is answered, with no turn (`ask_to_confirm`).
    facts: list[UUID] = []
    # Asked after the turn read a provider's data (the calendar): its words may be Google's,
    # so the turn the answer starts never reaches an endpoint that trains (report 47).
    provider_data: bool = False


@dataclass(frozen=True)
class OpenQuestion:
    id: UUID
    header: str
    question: str
    options: list[str]
    multi: bool
    tainted: bool
    expires_at: datetime
    ritual: bool = False  # raised by a ritual: not one of the three that may wait (A-39)
    confirms: bool = False  # asks whether facts are right: the ones tapped are kept as true


@dataclass(frozen=True)
class Answer:
    question_id: UUID
    chosen: tuple[str, ...] = ()
    other: str | None = None
    skip: bool = False


@dataclass(frozen=True)
class Said:
    """What the person answered, as the text of their next message."""

    text: str
    # One of the questions was asked after someone else's words entered the turn (ADR 0010).
    tainted: bool
    # The person wrote an answer in their own words ("something else"): only then is what
    # they said read into memory with the rest of the sitting; a tapped option is the
    # conversation, not a fact (the founder's live test of 2026-11-07, report 53).
    own_words: bool = False
    # One of the questions was asked after a provider's data was read (`QuestionContent`).
    provider_data: bool = False


class AnswerError(ValueError):
    """An answer that does not fit its question."""


# A question put in the reply's prose, not as a card (report 53 section 7, build 3): the
# one-question rule held only cards, and "which topic" was asked three times in prose in the
# founder's live test of 2026-11-07. A sentence ends at a full stop, a danda, a question or
# exclamation mark, or a line break. A list's number at the start of a line is part of its
# sentence: taken alone, "2." stayed behind when the question after it was cut (clarify,
# interview-me, 2026-11-08).
# A full stop between two digits ("2.5 hours", "Rs 1.5 lakh") ends no sentence.
_BODY = r"(?:[^.!?।\n]|(?<=[0-9])\.(?=[0-9]))"
_SENTENCES = re.compile(
    rf"\n+|(?:(?<![^\n])[ \t]*[0-9\u0966-\u096f]{{1,2}}[.)][ \t]+)?{_BODY}*[.!?।]+|{_BODY}+"
)
_NUMBER = re.compile(r"[ \t]*[0-9\u0966-\u096f]{1,2}[.)](?:[ \t]+|$)")
_MARKS = (".", "!", "?", "।")
PROSE_QUESTIONS_KEPT = 6  # of the assistant's earlier messages read for questions already put


def questions_in(text: str) -> list[str]:
    """The questions a reply puts in prose, as written, in order."""
    return [
        _NUMBER.sub("", s, count=1).strip() if _NUMBER.match(s) else s.strip()
        for s in _SENTENCES.findall(text)
        if s.strip().endswith("?")
    ]


def one_question(text: str, asked: Collection[str], *, streaming: bool = False) -> tuple[str, int]:
    """`text` with at most one question in prose, and none already put: a question whose
    normalized words are in `asked` (questions put in prose in earlier replies, settled cards)
    is cut, and after the first question kept every later one is cut. Returns the text and
    the number of questions found before the cut. With `streaming`, `text` is a reply so far:
    after the first question kept, a sentence not yet ended is held back, since it may be a
    question to cut, so what is shown only ever grows, a sentence at a time."""
    wanted = {normalize(q) for q in asked}
    kept: list[str] = []
    found = 0
    one = False
    line_start = True
    for sentence in _SENTENCES.findall(text):
        said = sentence.strip()
        starts, line_start = line_start, sentence.startswith("\n")
        if one and starts and _NUMBER.fullmatch(said):
            # A list's next number, its question not come yet or cut: held back or dropped.
            if streaming:
                break
            continue
        if not said.endswith("?"):
            if streaming and one and not (said.endswith(_MARKS) or sentence.startswith("\n")):
                break  # held back until its mark comes
            kept.append(sentence)
            continue
        found += 1
        bare = _NUMBER.sub("", said, count=1) if _NUMBER.match(said) else said
        if normalize(bare) in wanted or one:
            continue
        one = True
        kept.append(sentence)
    if found == 0:
        return text, 0
    return re.sub(r"\n{3,}", "\n\n", "".join(kept)).lstrip(), found


def asks_for_a_secret(text: str) -> bool:
    return _SECRET.search(text) is not None


def ask_tool(
    sessions: async_sessionmaker[AsyncSession],
    keyring: Keyring,
    user_id: UUID,
    *,
    tainted: Callable[[], bool] = lambda: False,
    now: datetime | None = None,
) -> Tool[AskUser]:
    """`tainted` says, when the question is asked, whether the turn has read someone else's
    words: the card then says so, since such words may have steered the question."""

    asked = 0  # in this turn: one question at a time, held by code and not by the prompt

    async def check(args: AskUser) -> str | None:
        if asked:
            return "one question a turn: wait for the user's answer"
        if asks_for_a_secret(" ".join([args.header, args.question, *args.options])):
            return "Sakha never asks for a password, a PIN or a code"
        if len({normalize(o) for o in args.options}) < len(args.options):
            return "the answers offered must differ"
        async with user_session(sessions, user_id) as db:
            waiting = await open_questions(db, keyring, user_id, now=now)
            settled = await settled_lately(db, keyring, user_id, now=now)
        wanted = normalize(args.question)
        if any(normalize(q.question) == wanted for q in waiting):
            return "that question is already waiting for the user"
        # The founder's live test of 2026-11-07: "which topic" was asked three times, each
        # time after an answer. A question settled in the last three days is not asked again.
        for question, status in settled:
            if normalize(question) == wanted:
                if status == "answered":
                    return "the user already answered that question: use the answer"
                return "the user skipped that question: go on with what you have"
        if len([q for q in waiting if not q.ritual]) >= MAX_OPEN:
            return f"{MAX_OPEN} questions already wait for the user: ask no more for now"
        return None

    async def ask(args: AskUser) -> str:
        nonlocal asked
        asked += 1
        question_id = uuid7()
        content = QuestionContent(
            header=args.header, question=args.question, options=args.options, multi=args.multi,
            provider_data=bool(provenance.held()),
        )  # fmt: skip
        async with user_session(sessions, user_id) as db:
            db.add(
                Question(
                    id=question_id,
                    user_id=user_id,
                    tainted=tainted(),
                    expires_at=(now or datetime.now(UTC)) + QUESTION_TTL,
                    content=await Sealer(db, keyring, user_id).seal(
                        "questions", question_id, content
                    ),
                )
            )
        return (
            "Asked: the user sees it as a card with these answers and replies in their next "
            "message. Say the question in one sentence in your reply, and do not act on a "
            "guess meanwhile."
        )

    return Tool(
        "ask_user",
        "Ask the user one question with two to four answers to pick from, when a request can "
        "be read more than one way or a date, person or item it needs is missing and your "
        "tools cannot find it. Never guess instead of asking.",
        "ask",
        frozenset({"none"}),
        AskUser,
        ask,
        check=check,
    )


@dataclass(frozen=True)
class AreaCard:
    """One life-area question as written, in one way of writing."""

    header: str
    question: str
    options: tuple[str, ...]
    multi: bool = False


# Rung 1 of ADR 0029: what Sakha asks about a part of the person's life nobody has spoken of.
# The words are written here and the area is picked by code, so no model words a question
# about an empty area from a guess. In the order they are asked. Health, money and faith are
# not here: a fact of those kinds is never kept from one tap (A-39), so Sakha waits to be told.
# Each card is written three ways (`chat.Language`); the Nepali is the founder's (A-59), in
# Devanagari and in Latin letters, and is not to be reworded by a model.
AREA_QUESTIONS: dict[str, dict[str, AreaCard]] = {
    "work": {
        "English": AreaCard(
            "Your work",
            "What is your work like at the moment?",
            (
                "A job with fixed hours",
                "My own business or shop",
                "Freelance or irregular work",
                "Not working right now",
            ),
        ),
        "Devanagari": AreaCard(
            "तपाईँको काम",
            "अहिले तपाईँको काम कस्तो छ?",
            (
                "जागिर (निश्चित समयको)",
                "आफ्नै व्यापार वा पसल",
                "फ्रिलान्स वा अनिश्चित काम",
                "अहिले काम गरेको छैन",
            ),
        ),
        "romanised": AreaCard(
            "Tapaiko kaam",
            "Ahile tapaiko kaam kasto chha?",
            (
                "Jagir (fixed time ko)",
                "Aafnai byapar wa pasal",
                "Freelance wa irregular kaam",
                "Ahile kaam gareko chhaina",
            ),
        ),
    },
    "home": {
        "English": AreaCard(
            "Your home",
            "Who do you live with?",
            ("Alone", "With family", "With my partner", "With friends or flatmates"),
        ),
        "Devanagari": AreaCard(
            "तपाईँको बसाइ",
            "तपाईँ को-कससँग बस्नुहुन्छ?",
            (
                "एक्लै",
                "परिवारसँग",
                "श्रीमान्/श्रीमती वा पार्टनरसँग",
                "साथीहरू वा रूममेट्सँग",
            ),
        ),
        "romanised": AreaCard(
            "Tapaiko basai",
            "Tapaiko basai kas-kassanga chha?",
            (
                "Eklai",
                "Pariwarsanga",
                "Partner sriman-srimatisanga",
                "Saathiharu wa roommatesanga",
            ),
        ),
    },
    "relationships": {
        "English": AreaCard(
            "Your people",
            "Is there someone you look after or have a duty to?",
            ("My parents", "My children", "My partner", "No one right now"),
            multi=True,
        ),
        "Devanagari": AreaCard(
            "तपाईँका नजिकका मान्छेहरू",
            "तपाईँले हेरचाह वा विशेष जिम्मेवारी लिनुपर्ने कोही हुनुहुन्छ?",
            ("बुबा-आमा", "छोरा-छोरी", "श्रीमान्/श्रीमती वा पार्टनर", "अहिले कोही छैन"),
            multi=True,
        ),
        "romanised": AreaCard(
            "Tapaika najikka manchheharu",
            "Tapaile herchaha wa jimmawari linuparne kohi hunuhunchha?",
            ("Buba-aama", "Chhora-chhori", "Partner", "Ahile kohi chhaina"),
            multi=True,
        ),
    },
    "learning": {
        "English": AreaCard(
            "Learning",
            "Are you studying or learning something now?",
            ("Yes, for an exam", "Yes, a course or a skill", "Not at the moment"),
        ),
        "Devanagari": AreaCard(
            "पढाइ र सिकाइ",
            "अहिले केही पढ्दै वा सिक्दै हुनुहुन्छ?",
            (
                "हजुर, परीक्षा/जाँचको तयारी गर्दैछु",
                "हजुर, कुनै कोर्स वा नयाँ सीप सिक्दैछु",
                "अहिले केही छैन",
            ),
        ),
        "romanised": AreaCard(
            "Padhai ra sikai",
            "Ahile kehi padhdai wa sikdai hunuhunchha?",
            ("Hajur, exam ko tayari", "Hajur, naya seep sikdai", "Ahile kehi chhaina"),
        ),
    },
    "interests": {
        "English": AreaCard(
            "Your own time",
            "What do you like to do when the time is your own?",
            (
                "Read or watch something",
                "Sport or exercise",
                "Music, art or making things",
                "Time with friends",
            ),
            multi=True,
        ),
        "Devanagari": AreaCard(
            "फुर्सदको समय",
            "फुर्सद हुँदा तपाईँलाई के गर्न मन पर्छ?",
            (
                "किताब पढ्ने वा चलचित्र/भिडियो हेर्ने",
                "खेलकुद वा व्यायाम",
                "संगीत, कला वा सिर्जनात्मक काम",
                "साथीभाइसँग भेटघाट र गफगाफ",
            ),
            multi=True,
        ),
        "romanised": AreaCard(
            "Fursadko samay",
            "Fursad hunda tapailai ke garna man parchha?",
            (
                "Kitab padhne wa video herne",
                "Khelkud wa byayam",
                "Sangeet, kala wa creative kaam",
                "Saathibhaisanga bhetghat",
            ),
            multi=True,
        ),
    },
}
# An area whose question was answered or skipped is not asked about again; one whose card ran
# out unseen is, after this long.
AREA_ASK_AGAIN = timedelta(days=30)


async def ask_about_area(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    counts: dict[str, int],
    *,
    language: str = "English",
    now: datetime | None = None,
) -> UUID | None:
    """One card about the first life area memory holds nothing about, or None when there is
    none to ask. Inside `user_session`. `counts` is the person's own confirmed facts by domain
    (`memory.retrieve.told`): while one of them is not filed under an area it may belong to
    any, so nothing is asked. One card a call, none while `MAX_OPEN` wait, and none about an
    area already asked about. `language` is how the person last wrote (`chat.language_of`):
    the card is in that. The answer comes back as the person's next message, like any other
    card's."""
    now = now or datetime.now(UTC)
    if any(domain not in AREAS for domain in counts):
        return None
    rows = (
        await db.execute(
            select(
                Question.area,
                Question.status,
                Question.expires_at,
                Question.created_at,
                Question.ritual,
            )
            .where(Question.user_id == user_id)
            .where((Question.status == "open") | Question.area.is_not(None))
        )
    ).all()
    waiting = [r for r in rows if r.status == "open" and r.expires_at > now and not r.ritual]
    if len(waiting) >= MAX_OPEN:
        return None
    asked = {
        r.area
        for r in rows
        if r.status in ("answered", "skipped")
        or r.expires_at > now
        or r.created_at > now - AREA_ASK_AGAIN
    }
    area = next((a for a in AREA_QUESTIONS if not counts.get(a) and a not in asked), None)
    if area is None:
        return None
    card = AREA_QUESTIONS[area].get(language) or AREA_QUESTIONS[area]["English"]
    question_id = uuid7()
    content = QuestionContent(
        header=card.header, question=card.question, options=list(card.options), multi=card.multi
    )
    db.add(
        Question(
            id=question_id,
            user_id=user_id,
            tainted=False,
            created_at=now,
            expires_at=now + QUESTION_TTL,
            area=area,
            content=await Sealer(db, keyring, user_id).seal("questions", question_id, content),
        )
    )
    await db.flush()
    return question_id


async def open_questions(
    db: AsyncSession, keyring: Keyring, user_id: UUID, *, now: datetime | None = None
) -> list[OpenQuestion]:
    """The cards waiting for the person, oldest first."""
    sealer = Sealer(db, keyring, user_id)
    rows = await db.scalars(
        select(Question)
        .where(Question.status == "open", Question.expires_at > (now or datetime.now(UTC)))
        .order_by(Question.created_at, Question.id)
    )
    cards: list[OpenQuestion] = []
    for row in rows:
        c = await sealer.open(QuestionContent, "questions", row.id, row.content)
        cards.append(
            OpenQuestion(
                row.id,
                c.header,
                c.question,
                c.options,
                c.multi,
                row.tainted,
                row.expires_at,
                row.ritual,
                bool(c.facts),
            )
        )
    return cards


async def _on_open_cards(
    db: AsyncSession, keyring: Keyring, user_id: UUID, now: datetime
) -> set[UUID]:
    """The facts an open card already asks about."""
    sealer = Sealer(db, keyring, user_id)
    rows = (
        await db.execute(
            select(Question.id, Question.content)
            .where(Question.user_id == user_id)
            .where(Question.status == "open", Question.expires_at > now)
        )
    ).all()
    asked: set[UUID] = set()
    for row in rows:
        content = await sealer.open(QuestionContent, "questions", row.id, row.content)
        asked.update(content.facts)
    return asked


async def settled_lately(
    db: AsyncSession, keyring: Keyring, user_id: UUID, *, now: datetime | None = None
) -> list[tuple[str, str]]:
    """The questions answered or skipped in the last `QUESTION_TTL`, as (question, status),
    newest first: one of them is not asked again."""
    since = (now or datetime.now(UTC)) - QUESTION_TTL
    sealer = Sealer(db, keyring, user_id)
    rows = await db.scalars(
        select(Question)
        .where(Question.status.in_(("answered", "skipped")), Question.answered_at > since)
        .order_by(Question.answered_at.desc())
    )
    settled: list[tuple[str, str]] = []
    for row in rows:
        c = await sealer.open(QuestionContent, "questions", row.id, row.content)
        settled.append((c.question, row.status))
    return settled


def _fits(content: QuestionContent, answer: Answer) -> tuple[list[str], str | None]:
    other = (answer.other or "").strip() or None
    chosen = list(dict.fromkeys(answer.chosen))
    if any(c not in content.options for c in chosen):
        raise AnswerError("not one of the answers offered")
    if not chosen and other is None:
        raise AnswerError("no answer given")
    if not content.multi and len(chosen) + (other is not None) > 1:
        raise AnswerError("this question takes one answer")
    return chosen, other


async def settle(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    answers: list[Answer],
    *,
    now: datetime | None = None,
) -> Said | None:
    """Answers or skips open questions, each at most once whichever device sends it, and
    returns what the person said as their next message (None when every one was skipped). A
    question that is no longer open is left alone; an answer that does not fit its question
    raises `AnswerError` before anything is written."""
    now = now or datetime.now(UTC)
    sealer = Sealer(db, keyring, user_id)
    said: list[str] = []
    tainted = own_words = provider_data = False
    fitted: list[tuple[Question, QuestionContent, Answer]] = []
    for answer in answers:
        row = await db.get(Question, answer.question_id)
        if row is None or row.status != "open" or row.expires_at <= now:
            continue
        content = await sealer.open(QuestionContent, "questions", row.id, row.content)
        if not answer.skip:
            content.chosen, content.other = _fits(content, answer)
        fitted.append((row, content, answer))
    for row, content, answer in fitted:
        claimed = await db.scalar(
            update(Question)
            .where(Question.id == row.id, Question.status == "open")
            .values(
                status="skipped" if answer.skip else "answered",
                answered_at=now,
                content=await sealer.seal("questions", row.id, content),
            )
            .returning(Question.id)
        )
        if claimed is None or answer.skip:  # another device answered first, or nothing said
            continue
        if content.facts:  # facts to confirm: code keeps the chosen ones, no turn is needed
            await _confirm_chosen(db, keyring, user_id, sealer, content)
            if content.other:  # what else they wrote is theirs to say, as for any card
                said.append(f"Q: {content.question}\nA: {content.other}")
                own_words = True
            continue
        given = ", ".join([*content.chosen, *([content.other] if content.other else [])])
        said.append(f"Q: {content.question}\nA: {given}")
        tainted = tainted or row.tainted
        own_words = own_words or bool(content.other)
        provider_data = provider_data or content.provider_data
    return Said("\n\n".join(said), tainted, own_words, provider_data) if said else None


async def _confirm_chosen(
    db: AsyncSession, keyring: Keyring, user_id: UUID, sealer: Sealer, content: QuestionContent
) -> None:
    """The person tapped these as right. Each is kept as true while it still waits; one that
    needs a second step (A-61) was never offered, and is checked again here."""
    by_label = dict(zip(content.options, content.facts, strict=True))
    for label in content.chosen:
        fact = await db.get(Fact, by_label[label])
        if fact is None or fact.status not in ("pending", "conflict"):
            continue
        said = await sealer.open(FactContent, "facts", fact.id, fact.content)
        if not said.needs_second_step:
            await confirm(db, keyring, user_id, fact.id)


# What a card that asks whether facts are right says, written three ways as the area cards
# are (`chat.Language`) and never by a model: the evening check-in's card, and the one raised
# after a stretch that left facts unconfirmed (report 53 section 4, A-107).
CONFIRM_CARDS: dict[str, tuple[str, str]] = {
    "English": (
        "Is this right?",
        "I caught these from what you said. Tap the ones that are right; fix the rest.",
    ),
    "Devanagari": (
        "यो ठिक हो?",
        "तपाईँले भनेकोबाट मैले यी कुरा टिपेँ। ठिक भएका छान्नुहोस्; बाँकी सच्याउनुहोस्।",
    ),
    "romanised": (
        "Yo thik ho?",
        "Tapaile bhaneko bata maile yi kura tipe. Thik bhayeka chhannuhos; baki sachyaunuhos.",
    ),
}
EVENING_HEADER, EVENING_QUESTION = CONFIRM_CARDS["English"]
CONFIRM_A_DAY = 3  # cards asking whether facts are right, in a day, outside chat (A-39)


async def ask_to_confirm(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    facts: list[StoredFact],
    *,
    language: str = "English",
    ritual: bool = True,
    now: datetime | None = None,
) -> UUID | None:
    """A card of facts read from what the person said, to keep with a tap: the ones they
    choose are confirmed by code when they answer, the rest stay as they are. A fact that
    needs a second step is left out (A-61). Raised by a ritual it is not one of the three
    questions that may wait (A-39); raised after a stretch it is. `language` is how the person
    wrote (`chat.language_of`). Inside `user_session`; None when no fact is left to ask: a
    fact an open card already asks about is never on a second one (the evening after a dump
    whose card still waits)."""
    now = now or datetime.now(UTC)
    on_cards = await _on_open_cards(db, keyring, user_id, now)
    by_label: dict[str, UUID] = {}
    for f in facts:
        label = f"{f.content.subject}: {f.content.predicate} {f.content.value}"
        if f.row.id in on_cards or f.content.needs_second_step or len(by_label) >= 4:
            continue
        by_label.setdefault(label, f.row.id)  # the answers offered must differ
    if not by_label:
        return None
    question_id = uuid7()
    header, question = CONFIRM_CARDS.get(language) or CONFIRM_CARDS["English"]
    content = QuestionContent(
        header=header,
        question=question,
        options=list(by_label),
        multi=True,
        facts=list(by_label.values()),
    )
    db.add(
        Question(
            id=question_id,
            user_id=user_id,
            tainted=False,
            created_at=now,
            expires_at=now + QUESTION_TTL,
            ritual=ritual,
            content=await Sealer(db, keyring, user_id).seal("questions", question_id, content),
        )
    )
    await db.flush()
    return question_id


async def ask_after_stretch(
    db: AsyncSession,
    keyring: Keyring,
    user_id: UUID,
    facts: list[StoredFact],
    *,
    language: str = "English",
    now: datetime | None = None,
) -> UUID | None:
    """After a stretch (a dump, or chat or Talk read into memory) left facts pending or in
    conflict: one card to keep them with a tap, in the person's language (report 53 section 4,
    A-107). None while such a card still waits (its facts wait for the next card, or for the
    evening check-in), past `CONFIRM_A_DAY` in a day, or when no fact may be asked about by
    tap. Inside `user_session`."""
    now = now or datetime.now(UTC)
    sealer = Sealer(db, keyring, user_id)
    rows = (
        await db.execute(
            select(Question.id, Question.content, Question.status, Question.expires_at)
            .where(Question.user_id == user_id)
            .where((Question.status == "open") | (Question.created_at > now - timedelta(days=1)))
        )
    ).all()
    today = 0
    for row in rows:
        content = await sealer.open(QuestionContent, "questions", row.id, row.content)
        if not content.facts:
            continue
        if row.status == "open" and row.expires_at > now:
            return None
        today += 1
    if today >= CONFIRM_A_DAY:
        return None
    return await ask_to_confirm(
        db, keyring, user_id, facts, language=language, ritual=False, now=now
    )
