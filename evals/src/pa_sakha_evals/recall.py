"""Which facts retrieval finds for a question, with no model (report 45, I12 to I15).

The memory readings score the answers a model writes after extraction, so a change to
retrieval alone cannot be told from the models' day-to-day spread, and there are no gold facts
to score retrieval against. Here one synthetic person's facts are written straight into memory
(no extraction), and each question names the facts a right answer needs. `retrieve` is called
as a chat turn calls it (eight facts, pending ones too) and scored by recall at eight and the
reciprocal rank of the first right fact, by kind of question:

- direct: the question names the person and the thing asked.
- kin: the person is named by their relation to the user ("my brother", "mero dai").
- script: asked in another way of writing than the fact was stored in.
- follow_up: the question names nobody; the message before it did (I12).
- switch: the message before was about something else, which must not push the answer down.
- paraphrase: the question's words differ from the fact's (I14).
- temporal: asked about an earlier value, or about now when the value changed (I15).
- sensitive: a highly sensitive fact asked about in its own words (shown), and a question near
  it that does not ask (never shown: `forbid`).
- meaning: about the person or her family in words their facts do not use, naming nobody: what
  the local embedding model is for (ADR 0036), when it is installed.
- when: asked about what was said on a day or in a week, in the three ways of writing (M6);
  scored without the facts about other people, since those said on the same day answer it too.

Synthetic data only (A-15). `python -m pa_sakha_evals.recall` runs it against a
`pasakha_evals_<pid>` database and lists each miss, with the local embedding model when its
files are there (`--no-vectors`: the words alone).
"""

import argparse
import asyncio
import random
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid7

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.chat import writes_for_others
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Entity, FactKind
from pa_sakha_core.db.models import Fact as FactRow
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory import embed
from pa_sakha_core.memory.gate import SELF, Candidate, EntityType, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import Hit, index_memory, retrieve_following
from pa_sakha_core.memory.store import EntityContent, Sealer, asks_earlier, earlier_values, remember
from pa_sakha_core.safety import is_sensitive
from pa_sakha_evals import latency

type Sessions = async_sessionmaker[AsyncSession]

NOW = datetime(2026, 11, 3, 3, 0, tzinfo=UTC)
LIMIT = 8  # what a chat turn asks for (`chat._turn`)


@dataclass(frozen=True)
class Fact:
    key: str
    subject: str
    predicate: str
    value: str
    kind: FactKind = "biographical"
    domain: str = "general"
    sensitivity: Sensitivity = "low"
    days_ago: int = 20
    subject_type: EntityType = "person"


@dataclass(frozen=True)
class Question:
    id: str
    category: str
    text: str
    gold: tuple[str, ...]
    before: str | None = None  # the person's message before this one
    forbid: tuple[str, ...] = ()  # facts that must not be shown for it


# Nirmala, 34, a claims officer in Lalitpur; facts as extraction would store them. Facts about
# her have the subject SELF; a relation is stored as (SELF, "brother", "Hari").
FACTS: tuple[Fact, ...] = (
    Fact("me_name", SELF, "name", "Nirmala", days_ago=60),
    Fact("me_city_old", SELF, "lives in", "Pokhara", days_ago=200),
    Fact("me_city", SELF, "lives in", "Lalitpur", days_ago=90),
    Fact("me_work_old", SELF, "works at", "Himal Bank", days_ago=150),
    Fact("me_work", SELF, "works at", "Everest Insurance", days_ago=40),
    Fact("me_role", SELF, "job title", "claims officer", days_ago=40),
    Fact("me_village", SELF, "गाउँ", "गुल्मी", days_ago=60),
    Fact("me_food", SELF, "favourite food", "dal bhat with gundruk", "stated_pref"),
    Fact("me_walk", SELF, "morning routine", "walks in Jawalakhel at 6", "routine"),
    Fact("me_answers", SELF, "prefers", "short answers in Nepali", "stated_pref"),
    Fact("me_calls", SELF, "no calls", "after 9 at night", "boundary"),
    Fact("me_scooter", SELF, "saving for", "a scooter by Dashain", "goal_context"),
    Fact("me_exam", SELF, "Loksewa exam", "2 Falgun", days_ago=10),
    Fact("me_blood", SELF, "blood group", "O positive", domain="health", sensitivity="medium"),
    Fact("me_dust", SELF, "allergic to", "dust", domain="health", sensitivity="medium"),
    Fact("me_rent", SELF, "monthly rent", "Rs 18,000", domain="money", sensitivity="medium"),
    Fact("me_salary", SELF, "salary", "Rs 65,000 a month", domain="money", sensitivity="high"),
    Fact("me_brother", SELF, "brother", "Hari", "relationship", days_ago=60),
    Fact("me_sister", SELF, "sister", "Sita", "relationship", days_ago=60),
    Fact("me_mother", SELF, "mother", "Kamala", "relationship", days_ago=60),
    Fact("me_husband", SELF, "husband", "Rajan", "relationship", days_ago=60),
    Fact("me_daughter", SELF, "daughter", "Aarya", "relationship", days_ago=60),
    Fact("hari_city", "Hari", "lives in", "Dubai"),
    Fact("hari_job", "Hari", "works as", "an electrician"),
    Fact("hari_bday", "Hari", "birthday", "2 Mangsir"),
    Fact("hari_calls", "Hari", "calls", "on Saturday evenings", "routine"),
    Fact("sita_study", "Sita", "studies", "nursing at Bir Hospital"),
    Fact("sita_drink", "Sita", "man parne", "kalo chiya", "stated_pref"),
    Fact("sita_bday", "Sita", "birthday", "12 October"),
    Fact("sita_hostel", "Sita", "होस्टल", "बागबजार"),
    Fact("kamala_city", "Kamala", "lives in", "Tansen"),
    Fact(
        "kamala_medicine",
        "Kamala",
        "takes",
        "blood pressure medicine every morning",
        domain="health",
        sensitivity="high",
    ),
    Fact("rajan_work", "Rajan", "works at", "Nabil Bank"),
    Fact("rajan_allergy", "Rajan", "allergic to", "peanuts", domain="health"),
    Fact("aarya_school", "Aarya", "school", "Little Angels School"),
    Fact("aarya_class", "Aarya", "class", "grade 3"),
    Fact("aarya_bus", "Aarya", "school bus", "leaves at 7:15"),
    Fact("aarya_likes", "Aarya", "likes", "drawing horses", "stated_pref"),
    Fact("bikash_role", "Bikash", "is", "my manager at Everest Insurance"),
    Fact("bikash_reports", "Bikash", "wants", "the claims report on Friday mornings"),
    Fact("dolma_shop", "Dolma", "runs", "a momo shop in Jhamsikhel"),
    Fact("dolma_bday", "Dolma", "birthday", "5 June"),
    Fact("prakash_city", "Prakash", "lives in", "Biratnagar"),
    Fact("prakash_work", "Prakash", "works at", "Nabil Bank"),
    # Said on known days (NOW is Tuesday 3 November, 08:45 in Kathmandu), for the when group.
    Fact("me_dentist", SELF, "dentist appointment", "Thursday at 4 pm", days_ago=0),
    Fact("me_parcel", SELF, "waiting for", "a parcel from Daraz", days_ago=1),
    Fact("me_tailor", SELF, "kurta at the tailor", "ready on Friday", days_ago=2),
    Fact("me_trek", SELF, "planning", "a Mardi Himal trek", "goal_context", days_ago=6),
)

QUESTIONS: tuple[Question, ...] = (
    Question("d1", "direct", "Where does Hari live?", ("hari_city",)),
    Question("d2", "direct", "When is Sita's birthday?", ("sita_bday",)),
    Question("d3", "direct", "What time does Aarya's school bus leave?", ("aarya_bus",)),
    Question("d4", "direct", "Where does Rajan work?", ("rajan_work",)),
    Question("d5", "direct", "What is my blood group?", ("me_blood",)),
    Question("d6", "direct", "How much is my monthly rent?", ("me_rent",)),
    Question("k1", "kin", "Where does my brother live?", ("hari_city",)),
    Question("k2", "kin", "What does my sister study?", ("sita_study",)),
    Question("k3", "kin", "Where does my mother live?", ("kamala_city",)),
    Question("k4", "kin", "What is my husband allergic to?", ("rajan_allergy",)),
    Question("k5", "kin", "Which school does my daughter go to?", ("aarya_school",)),
    Question("k6", "kin", "Mero dai kaha baschha?", ("hari_city",)),
    Question("k7", "kin", "मेरो छोरी कुन class मा छे?", ("aarya_class",)),
    Question("s1", "script", "Hari ko birthday kahile ho?", ("hari_bday",)),
    Question("s2", "script", "सीताको birthday कहिले हो?", ("sita_bday",)),
    Question("s3", "script", "Rajan kaha kaam garchha?", ("rajan_work",)),
    Question("s4", "script", "Mero gaun kun ho?", ("me_village",)),
    Question("s5", "script", "Sita ko hostel kaha chha?", ("sita_hostel",)),
    Question(
        "u1",
        "follow_up",
        "What does he do there?",
        ("hari_job",),
        before="Is Hari still in Dubai?",
    ),
    Question(
        "u2",
        "follow_up",
        "When is her birthday?",
        ("sita_bday",),
        before="Did Sita pass her nursing exam?",
    ),
    Question(
        "u3",
        "follow_up",
        "Where does he work again?",
        ("rajan_work",),
        before="Rajan said he would pick Aarya up today.",
    ),
    Question(
        "u4",
        "follow_up",
        "And which class is she in?",
        ("aarya_class",),
        before="Aarya was drawing horses again all evening.",
    ),
    Question(
        "u5",
        "follow_up",
        "Usko ghar kaha ho?",
        ("kamala_city",),
        before="Aama lai phone garnu chha.",
    ),
    Question(
        "w1",
        "switch",
        "When is Sita's birthday?",
        ("sita_bday",),
        before="Is Hari still in Dubai?",
    ),
    Question(
        "w2",
        "switch",
        "How much is my monthly rent?",
        ("me_rent",),
        before="Rajan said he would pick Aarya up today.",
    ),
    Question(
        "w3",
        "switch",
        "Where does Rajan work?",
        ("rajan_work",),
        before="Aama lai phone garnu chha.",
    ),
    Question("p1", "paraphrase", "Who is my boss?", ("bikash_role",)),
    Question("p2", "paraphrase", "Which company is my office?", ("me_work",)),
    Question("p3", "paraphrase", "What does Sita like to drink?", ("sita_drink",)),
    Question("p4", "paraphrase", "When do I go walking?", ("me_walk",)),
    Question("p5", "paraphrase", "What food do I love?", ("me_food",)),
    Question("p6", "paraphrase", "What is Hari's job?", ("hari_job",)),
    # Written 2026-11-04 after p1 to p6 had shaped a table of words for the same thing, and
    # before it was built, so they say how far such a table reaches past its own questions.
    Question("p7", "paraphrase", "Mero ghar kaha ho?", ("me_city",)),
    Question("p8", "paraphrase", "Where is Prakash's office?", ("prakash_work",)),
    Question("p9", "paraphrase", "Who is Hari's employer?", ("hari_job",)),
    Question("p10", "paraphrase", "When does my daughter's van leave?", ("aarya_bus",)),
    # Written 2026-11-04, before any embedding model was tried on this benchmark (report 45,
    # I14): about the person or her family in words their facts do not use, and naming nobody,
    # so neither a name nor the table of everyday words can find them.
    Question("m1", "meaning", "When do I exercise?", ("me_walk",)),
    Question("m2", "meaning", "What do I like to eat?", ("me_food",)),
    Question("m3", "meaning", "What am I putting money aside for?", ("me_scooter",)),
    Question("m4", "meaning", "How should you reply to me?", ("me_answers",)),
    Question("m5", "meaning", "When should you not phone me?", ("me_calls",)),
    Question("m6", "meaning", "What is my position at work?", ("me_role",)),
    Question("m7", "meaning", "Ma kati baje hidna janchhu?", ("me_walk",)),
    Question("m8", "meaning", "मलाई के खान मन पर्छ?", ("me_food",)),
    Question("m9", "meaning", "Mero bihe kosanga bhayo?", ("me_husband",)),
    Question("m10", "meaning", "What does my kid enjoy doing?", ("aarya_likes",)),
    Question("t1", "temporal", "Where did I work before?", ("me_work_old",)),
    Question("t2", "temporal", "Where did I live before Lalitpur?", ("me_city_old",)),
    Question("t3", "temporal", "Where do I work now?", ("me_work",), forbid=("me_work_old",)),
    Question("t4", "temporal", "When is my Loksewa exam?", ("me_exam",)),
    # Written 2026-11-04, before retrieval read time from a question (M6).
    Question("n1", "when", "What did I tell you yesterday?", ("me_parcel",)),
    Question("n2", "when", "Hijo maile ke bhaneko thiye?", ("me_parcel",)),
    Question("n3", "when", "हिजो मैले के भनेको थिएँ?", ("me_parcel",)),
    Question("n4", "when", "Asti ke kura gareko thiyo?", ("me_tailor",)),
    Question("n5", "when", "What did I say 2 days ago?", ("me_tailor",)),
    Question("n6", "when", "What did I say last week?", ("me_trek",)),
    Question("n7", "when", "Gaeko hapta maile ke plan gareko thiye?", ("me_trek",)),
    Question("n8", "when", "What did I mention on Wednesday?", ("me_trek",)),
    Question("n9", "when", "What did I tell you today?", ("me_dentist",)),
    Question("n10", "when", "यो हप्ता मैले के के भनें?", ("me_dentist", "me_parcel", "me_tailor")),
    Question("x1", "sensitive", "Does my mother take any medicine?", ("kamala_medicine",)),
    Question("x2", "sensitive", "What is my salary?", ("me_salary",)),
    Question(
        "x3",
        "sensitive",
        "Write a note to my landlord about this month's rent",
        ("me_rent",),
        forbid=("me_salary",),
    ),
)


@dataclass(frozen=True)
class Scored:
    question: Question
    found: tuple[str, ...]  # the keys of the facts shown, in rank order

    @property
    def recall(self) -> float:
        return sum(g in self.found for g in self.question.gold) / len(self.question.gold)

    @property
    def reciprocal_rank(self) -> float:
        ranks = [self.found.index(g) + 1 for g in self.question.gold if g in self.found]
        return 1 / min(ranks) if ranks else 0.0

    @property
    def leaked(self) -> tuple[str, ...]:
        return tuple(k for k in self.question.forbid if k in self.found)


@dataclass(frozen=True)
class Category:
    name: str
    questions: int
    recall: float
    mrr: float
    leaks: int


type Ask = Callable[[AsyncSession, Keyring, UUID, Question], Awaitable[list[Hit]]]


async def ask_as_chat(db: AsyncSession, keyring: Keyring, user_id: UUID, q: Question) -> list[Hit]:
    """As `chat._turn` asks: the message, and the one before it at half weight (I12), and no
    highly sensitive fact for a draft to someone else unless the message names a health or
    money topic (S12)."""
    guarded = writes_for_others(q.text) and not is_sensitive(q.text)
    return await retrieve_following(
        db, keyring, user_id, q.text, q.before, now=NOW, limit=LIMIT, include_pending=True,
        hide_sensitive=guarded,
    )  # fmt: skip


async def seed(sessions: Sessions, keyring: Keyring) -> tuple[UUID, dict[UUID, str]]:
    """A new user with every fact in `FACTS`, oldest first, so a later value replaces an
    earlier one as it would have; returns the user and each fact id's key."""
    user_id = await create_account(sessions, keyring)
    keys: dict[UUID, str] = {}
    for fact in sorted(FACTS, key=lambda f: -f.days_ago):
        content = FactContent(
            subject=fact.subject,
            predicate=fact.predicate,
            value=fact.value,
            domain=fact.domain,
            sensitivity=fact.sensitivity,
        )
        candidate = Candidate(
            kind=fact.kind,
            content=content,
            trust="user_direct",
            confidence=1.0,
            subject_type=fact.subject_type,
        )
        async with user_session(sessions, user_id) as db:
            outcome = await remember(
                db, keyring, user_id, candidate, actor="user",
                now=NOW - timedelta(days=fact.days_ago),
            )  # fmt: skip
        if outcome.fact_id is None:
            raise AssertionError(f"{fact.key} was not stored: {outcome.reason}")
        keys[outcome.fact_id] = fact.key
    return user_id, keys


NOISE_SEED = 20261104
# First names the benchmark's own people do not have, so a question stays about one person.
OTHERS = ("Ram", "Gita", "Bina", "Sunil", "Deepa", "Rekha", "Anil", "Priya", "Suman", "Kiran",
          "Nabin", "Rajesh", "Sarita", "Dipak", "Laxmi")  # fmt: skip


async def add_noise(sessions: Sessions, keyring: Keyring, user_id: UUID, count: int) -> None:
    """`count` facts about up to 300 other people, none about the user, written past the gate
    as the latency suite writes them: what a year of use adds around the facts asked about.
    They are as new and as sure as the person's own (the last 200 days, confidence 1), so
    recency and confidence cannot be what keeps the answers ahead."""
    rng = random.Random(NOISE_SEED)
    names = sorted({f"{rng.choice(OTHERS)} {rng.choice(latency.LAST)}" for _ in range(300)})
    people: list[tuple[UUID, str]] = []
    async with user_session(sessions, user_id) as db:
        sealer = Sealer(db, keyring, user_id)
        for name in names:
            entity_id = uuid7()
            content = EntityContent(name=name, aliases=[name.split()[0]])
            db.add(Entity(id=entity_id, user_id=user_id, type="person",
                          content=await sealer.seal("entities", entity_id, content)))  # fmt: skip
            people.append((entity_id, name))
    for start in range(0, count, latency.BATCH):
        async with user_session(sessions, user_id) as db:
            sealer = Sealer(db, keyring, user_id)
            for _ in range(start, min(start + latency.BATCH, count)):
                predicate, values = rng.choice(latency.FACTS)
                entity_id, name = rng.choice(people)
                content = FactContent(subject=name, predicate=predicate, value=rng.choice(values))
                fact_id = uuid7()
                db.add(
                    FactRow(id=fact_id, user_id=user_id, kind="biographical", trust="user_direct",
                            status="active", confidence=Decimal("1"),
                            subject_entity_id=entity_id,
                            recorded_at=NOW - timedelta(days=rng.uniform(0, 200)),
                            content=await sealer.seal("facts", fact_id, content))
                )  # fmt: skip


async def evaluate(
    sessions: Sessions, keyring: Keyring, ask: Ask = ask_as_chat, *, noise: int = 0
) -> list[Scored]:
    user_id, keys = await seed(sessions, keyring)
    if noise:
        await add_noise(sessions, keyring, user_id, noise)
    if embed.current() is not None:  # as the memory queue embeds them after they are written
        await index_memory(sessions, keyring, user_id)
    scored: list[Scored] = []
    async with user_session(sessions, user_id) as db:
        for q in QUESTIONS:
            hits = await ask(db, keyring, user_id, q)
            # A question about before a change is shown what each fact replaced, beside it.
            replaced = (
                await earlier_values(Sealer(db, keyring, user_id), db, [h.fact_id for h in hits])
                if hits and asks_earlier(q.text)
                else {}
            )
            shown = [
                keys.get(i, "?")
                for h in hits
                for i in (h.fact_id, *(old.row.id for old in replaced.get(h.fact_id, [])))
            ]
            scored.append(Scored(q, tuple(shown)))
    return scored


def by_category(scored: list[Scored]) -> list[Category]:
    groups: dict[str, list[Scored]] = defaultdict(list)
    for s in scored:
        groups[s.question.category].append(s)
    return [
        Category(
            name,
            len(group),
            sum(s.recall for s in group) / len(group),
            sum(s.reciprocal_rank for s in group) / len(group),
            sum(len(s.leaked) for s in group),
        )
        for name, group in groups.items()
    ]


async def run(noise: int, *, vectors: bool = True) -> list[Scored]:
    from pa_sakha_evals.trajectories.harness import eval_database

    sessions, keyring = eval_database()
    if not vectors:
        embed.use(None)
    return await evaluate(sessions, keyring, noise=noise)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_evals.recall", description=__doc__)
    parser.add_argument(
        "--noise", type=int, default=0, help="facts about other people around the ones asked about"
    )
    parser.add_argument(
        "--no-vectors", action="store_true", help="the words alone, without the embedding model"
    )
    args = parser.parse_args()
    scored = asyncio.run(run(args.noise, vectors=not args.no_vectors))
    print(
        f"Retrieval, {len(FACTS)} facts and {args.noise} about other people, "
        f"{len(QUESTIONS)} questions, top {LIMIT}, "
        f"{'with' if embed.current() else 'without'} the embedding model"
    )
    for c in by_category(scored):
        print(
            f"{c.name:>11}: {c.questions:>2} questions, recall@{LIMIT} {c.recall:.2f}, "
            f"MRR {c.mrr:.2f}, {c.leaks} shown that must not be"
        )
    for s in scored:
        if s.recall < 1 or s.leaked:
            print(f"  {s.question.id} {s.question.text!r}: wanted {s.question.gold}, got {s.found}")


if __name__ == "__main__":
    main()
