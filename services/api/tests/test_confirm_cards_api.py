"""Report 53 section 6, suite 3, through the API: a card asking whether facts read from a
stretch are right, answered by a tap, by a spoken choice through `/v1/voice/words` and by
typed words; and a card that expired. Only a chosen fact is kept, as `user_confirmed`; a
health fact is never on the card; typed words and an expired card confirm nothing."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from api_harness import Api
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Fact, Question
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.runtime import MeteredCall
from pa_sakha_core.memory.gate import SELF, Candidate, FactContent
from pa_sakha_core.memory.store import Sealer, load_facts, remember
from pa_sakha_core.questions import QUESTION_TTL, ask_after_stretch
from pa_sakha_core.speech import Heard

Sessions = async_sessionmaker[AsyncSession]
KTM = "Asia/Kathmandu"
CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 2000
# Medium: at low sensitivity and high confidence the gate keeps a fact without asking.
ANU = FactContent(subject="Anu", predicate="lives in", value="Pokhara", sensitivity="medium")
WORK = FactContent(subject=SELF, predicate="works at", value="Daraz", sensitivity="medium")
ASTHMA = FactContent(subject=SELF, predicate="condition", value="asthma", domain="health")


def _hears(api: Api, text: str) -> None:
    async def transcribe(audio: bytes, kind: str) -> Heard:
        del audio, kind
        call = MeteredCall(
            tier="stt", endpoint="whisper", model="whisper-large-v3", input_tokens=0,
            cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
            cost_usd=Decimal("0.0003"), fallback=False, zdr=True,
        )  # fmt: skip
        return Heard(text=text, language="english", seconds=2.0, call=call)

    assert api.app is not None
    api.app.state.transcribe = transcribe


async def _read_from_a_stretch(
    sessions: Sessions, keyring: Keyring, user: UUID, *, at: datetime | None = None
) -> dict[str, UUID]:
    """Three facts the extractor read and left pending, and the card raised after it."""
    ids: dict[str, UUID] = {}
    async with user_session(sessions, user) as db:
        for name, content in (("anu", ANU), ("work", WORK), ("asthma", ASTHMA)):
            candidate = Candidate(
                kind="biographical", content=content, trust="inferred", confidence=0.95
            )
            outcome = await remember(db, keyring, user, candidate, actor="extractor")
            assert outcome.fact_id is not None
            ids[name] = outcome.fact_id
    async with user_session(sessions, user) as db:
        left = await load_facts(Sealer(db, keyring, user), db, ("pending",))
        assert {f.row.id for f in left} == set(ids.values())
        assert await ask_after_stretch(db, keyring, user, left, now=at) is not None
    return ids


async def _facts(sessions: Sessions, user: UUID) -> dict[UUID, tuple[str, str]]:
    async with user_session(sessions, user) as db:
        return {f.id: (f.status, f.trust) for f in await db.scalars(select(Fact))}


async def test_a_spoken_choice_keeps_only_that_fact_and_health_is_never_on_the_card(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_confirming")
    user = await find_identity(sessions, PROVIDER, "user_confirming")
    assert user is not None
    ids = await _read_from_a_stretch(sessions, keyring, user)

    (card,) = (await api.client.get("/v1/questions", headers=headers)).json()
    assert card["multi"] is True
    assert card["options"] == ["Anu: lives in Pokhara", "me: works at Daraz"]
    assert not any("asthma" in o for o in card["options"])  # health needs a second step

    _hears(api, "the second one")
    words = await api.client.post(
        "/v1/voice/words", headers=headers, data={"question_id": card["id"]},
        files={"audio": ("said.ogg", CLIP, "audio/ogg")},
    )  # fmt: skip
    assert words.status_code == 200, words.text
    choice = words.json()["choice"]
    assert choice == "me: works at Daraz"
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []  # no turn yet

    answered = await api.client.post(
        "/v1/questions/answers",
        headers=headers,
        json={"answers": [{"id": card["id"], "chosen": [choice]}], "timezone": KTM},
    )
    assert answered.status_code == 200, answered.text
    facts = await _facts(sessions, user)
    assert facts[ids["work"]] == ("active", "user_confirmed")
    assert facts[ids["anu"]][0] == "pending"  # not chosen: it waits
    assert facts[ids["asthma"]][0] == "pending"
    assert (await api.client.get("/v1/questions", headers=headers)).json() == []


async def test_typed_words_on_the_card_confirm_nothing_by_code(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    """Written words are the person's own: read with the rest of the sitting, never taken by
    code for a tap on an option."""
    headers = await api.adult("user_typing_back")
    user = await find_identity(sessions, PROVIDER, "user_typing_back")
    assert user is not None
    ids = await _read_from_a_stretch(sessions, keyring, user)
    (card,) = (await api.client.get("/v1/questions", headers=headers)).json()
    answered = await api.client.post(
        "/v1/questions/answers",
        headers=headers,
        json={"answers": [{"id": card["id"], "other": "Anu moved to Butwal"}], "timezone": KTM},
    )
    assert answered.status_code == 200, answered.text
    facts = await _facts(sessions, user)
    assert [facts[i][0] for i in ids.values()] == ["pending", "pending", "pending"]


async def test_a_card_that_expired_keeps_its_facts_waiting(
    api: Api, sessions: Sessions, keyring: Keyring
) -> None:
    headers = await api.adult("user_too_late")
    user = await find_identity(sessions, PROVIDER, "user_too_late")
    assert user is not None
    raised = datetime.now(UTC) - QUESTION_TTL - timedelta(hours=1)
    ids = await _read_from_a_stretch(sessions, keyring, user, at=raised)
    assert (await api.client.get("/v1/questions", headers=headers)).json() == []
    async with user_session(sessions, user) as db:
        (card_id,) = (await db.scalars(select(Question.id))).all()
    late = await api.client.post(
        "/v1/questions/answers",
        headers=headers,
        json={
            "answers": [{"id": str(card_id), "chosen": ["me: works at Daraz"]}],
            "timezone": KTM,
        },
    )
    assert late.json() == {"turn": None}
    facts = await _facts(sessions, user)
    assert [facts[i][0] for i in ids.values()] == ["pending", "pending", "pending"]
