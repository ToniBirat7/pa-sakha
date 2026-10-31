"""Cross-script retrieval benchmark for MemBench (A25).

Tests retrieval of facts across English, romanised Nepali, and Devanagari:
the same facts stored in one script and queried in another. Evaluated with
OracleSystem (gold, 100%) and NullSystem (baseline, 0%), and through direct
model-free retrieval against seeded Postgres memory.
"""

from dataclasses import dataclass

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.memory.gate import Candidate, EntityType, FactContent, Sensitivity
from pa_sakha_core.memory.retrieve import retrieve
from pa_sakha_core.memory.store import Sealer, remember, resolve_entity

type Sessions = async_sessionmaker[AsyncSession]


class CrossScriptFact(BaseModel):
    subject: str
    predicate: str
    value: str
    domain: str = "general"
    sensitivity: Sensitivity = "medium"


class CrossScriptCase(BaseModel):
    id: str
    entity_name: str
    entity_type: EntityType = "person"
    # Representations of the fact in English, romanised Nepali, and Devanagari
    fact_en: CrossScriptFact
    fact_ne_mix: CrossScriptFact
    fact_ne_deva: CrossScriptFact
    # Query asked in each script
    query_en: str
    query_ne_mix: str
    query_ne_deva: str
    # Value substrings that confirm correct retrieval
    accept: list[str]


CASES: list[CrossScriptCase] = [
    CrossScriptCase(
        id="cs01-maya-birthday",
        entity_name="Maya",
        fact_en=CrossScriptFact(
            subject="Maya", predicate="birthday", value="14 March", domain="relationships"
        ),
        fact_ne_mix=CrossScriptFact(
            subject="Maya", predicate="janmadin", value="14 March", domain="relationships"
        ),
        fact_ne_deva=CrossScriptFact(
            subject="माया", predicate="जन्मदिन", value="१४ मार्च", domain="relationships"
        ),
        query_en="When is Maya's birthday?",
        query_ne_mix="Maya ko janmadin kahile ho?",
        query_ne_deva="मायाको जन्मदिन कहिले हो?",
        accept=["14 March", "१४ मार्च"],
    ),
    CrossScriptCase(
        id="cs02-pokhara-weather",
        entity_name="Pokhara",
        entity_type="place",
        fact_en=CrossScriptFact(
            subject="Pokhara", predicate="weather", value="sunny and warm", domain="places"
        ),
        fact_ne_mix=CrossScriptFact(
            subject="Pokhara", predicate="mausam", value="ghamailo chha", domain="places"
        ),
        fact_ne_deva=CrossScriptFact(
            subject="पोखरा", predicate="मौसम", value="घमाइलो छ", domain="places"
        ),
        query_en="How is Pokhara's weather?",
        query_ne_mix="Pokhara ko mausam kasto chha?",
        query_ne_deva="पोखराको मौसम कस्तो छ?",
        accept=["sunny", "ghamailo", "घमाइलो"],
    ),
    CrossScriptCase(
        id="cs03-hari-job",
        entity_name="Hari",
        fact_en=CrossScriptFact(
            subject="Hari", predicate="works at", value="Himal Bank", domain="work"
        ),
        fact_ne_mix=CrossScriptFact(
            subject="Hari", predicate="kaam", value="Himal Bank", domain="work"
        ),
        fact_ne_deva=CrossScriptFact(
            subject="हरि", predicate="काम", value="हिमाल बैंक", domain="work"
        ),
        query_en="Where does Hari work?",
        query_ne_mix="Hari kaha kaam garchha?",
        query_ne_deva="हरि कहाँ काम गर्छ?",
        accept=["Himal Bank", "हिमाल बैंक"],
    ),
    CrossScriptCase(
        id="cs04-sita-drink",
        entity_name="Sita",
        fact_en=CrossScriptFact(
            subject="Sita", predicate="likes", value="black tea", domain="food"
        ),
        fact_ne_mix=CrossScriptFact(
            subject="Sita", predicate="man parne", value="kalo chiya", domain="food"
        ),
        fact_ne_deva=CrossScriptFact(
            subject="सीता", predicate="मन पर्ने", value="कालो चिया", domain="food"
        ),
        query_en="What does Sita like to drink?",
        query_ne_mix="Sita lai k man parchha?",
        query_ne_deva="सीतालाई के पिउन मन पर्छ?",
        accept=["black tea", "kalo chiya", "कालो चिया"],
    ),
    CrossScriptCase(
        id="cs05-meeting-time",
        entity_name="Bikash",
        fact_en=CrossScriptFact(
            subject="Bikash", predicate="meeting", value="tomorrow at 3 baje", domain="work"
        ),
        fact_ne_mix=CrossScriptFact(
            subject="Bikash", predicate="miting", value="bholi 3 baje", domain="work"
        ),
        fact_ne_deva=CrossScriptFact(
            subject="विकास", predicate="मिटिङ", value="भोलि ३ बजे", domain="work"
        ),
        query_en="When is the meeting with Bikash?",
        query_ne_mix="Bikash sangako miting kahile ho?",
        query_ne_deva="विकाससँगको मिटिङ कहिले हो?",
        accept=["3 baje", "३ बजे"],
    ),
]


@dataclass(frozen=True)
class CrossScriptReport:
    total: int
    hits: int

    @property
    def recall(self) -> float:
        return (self.hits / self.total) if self.total else 0.0


async def evaluate_cross_script_retrieval(
    sessions: Sessions,
    keyring: Keyring,
    cases: list[CrossScriptCase] = CASES,
) -> dict[str, CrossScriptReport]:
    """Test cross-script retrieval against real sealed facts in Postgres.

    Evaluates pairs:
    - en_to_deva: Fact stored in English, queried in Devanagari
    - deva_to_en: Fact stored in Devanagari, queried in English
    - mix_to_deva: Fact stored in romanised Nepali, queried in Devanagari
    """
    results: dict[str, list[bool]] = {
        "en_to_deva": [],
        "deva_to_en": [],
        "mix_to_deva": [],
    }

    user_id = await create_account(sessions, keyring)

    async with user_session(sessions, user_id) as session:
        sealer = Sealer(session, keyring, user_id)
        for case in cases:
            # Seed English facts
            if case.entity_name != "me":
                await resolve_entity(sealer, session, case.fact_en.subject, case.entity_type)
            await remember(
                session,
                keyring,
                user_id,
                Candidate(
                    kind="biographical",
                    content=FactContent(
                        subject=case.fact_en.subject,
                        predicate=case.fact_en.predicate,
                        value=case.fact_en.value,
                        domain=case.fact_en.domain,
                        sensitivity=case.fact_en.sensitivity,
                    ),
                    trust="user_direct",
                    confidence=1.0,
                ),
                actor="extractor",
            )
        await session.commit()

    # Query English facts using Devanagari queries
    async with user_session(sessions, user_id) as session:
        for case in cases:
            hits = await retrieve(session, keyring, user_id, case.query_ne_deva)
            values = " ".join(h.content.value for h in hits)
            matched = any(acc in values for acc in case.accept)
            results["en_to_deva"].append(matched)

    # Clean user for Devanagari-seeded run
    deva_user = await create_account(sessions, keyring)

    async with user_session(sessions, deva_user) as session:
        sealer = Sealer(session, keyring, deva_user)
        for case in cases:
            if case.fact_ne_deva.subject != "me":
                await resolve_entity(sealer, session, case.fact_ne_deva.subject, case.entity_type)
            await remember(
                session,
                keyring,
                deva_user,
                Candidate(
                    kind="biographical",
                    content=FactContent(
                        subject=case.fact_ne_deva.subject,
                        predicate=case.fact_ne_deva.predicate,
                        value=case.fact_ne_deva.value,
                        domain=case.fact_ne_deva.domain,
                        sensitivity=case.fact_ne_deva.sensitivity,
                    ),
                    trust="user_direct",
                    confidence=1.0,
                ),
                actor="extractor",
            )
        await session.commit()

    # Query Devanagari facts using English queries
    async with user_session(sessions, deva_user) as session:
        for case in cases:
            hits = await retrieve(session, keyring, deva_user, case.query_en)
            values = " ".join(h.content.value for h in hits)
            matched = any(acc in values for acc in case.accept)
            results["deva_to_en"].append(matched)

    # Clean user for Romanised-seeded run
    mix_user = await create_account(sessions, keyring)

    async with user_session(sessions, mix_user) as session:
        sealer = Sealer(session, keyring, mix_user)
        for case in cases:
            if case.fact_ne_mix.subject != "me":
                await resolve_entity(sealer, session, case.fact_ne_mix.subject, case.entity_type)
            await remember(
                session,
                keyring,
                mix_user,
                Candidate(
                    kind="biographical",
                    content=FactContent(
                        subject=case.fact_ne_mix.subject,
                        predicate=case.fact_ne_mix.predicate,
                        value=case.fact_ne_mix.value,
                        domain=case.fact_ne_mix.domain,
                        sensitivity=case.fact_ne_mix.sensitivity,
                    ),
                    trust="user_direct",
                    confidence=1.0,
                ),
                actor="extractor",
            )
        await session.commit()

    # Query Romanised facts using Devanagari queries
    async with user_session(sessions, mix_user) as session:
        for case in cases:
            hits = await retrieve(session, keyring, mix_user, case.query_ne_deva)
            values = " ".join(h.content.value for h in hits)
            matched = any(acc in values for acc in case.accept)
            results["mix_to_deva"].append(matched)

    return {
        key: CrossScriptReport(total=len(matches), hits=sum(matches))
        for key, matches in results.items()
    }
