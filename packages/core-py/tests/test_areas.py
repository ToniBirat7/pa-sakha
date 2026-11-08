"""Facts about the person are filed under a life area by a small call of its own (ADR 0029)."""

from typing import Any
from uuid import UUID

from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.coverage import coverage
from pa_sakha_core.db.accounts import create_account
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import FactVersion, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry, prompt_hash
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.areas import (
    INSTRUCTIONS,
    WORDS,
    Filed,
    Filing,
    filed_areas,
    label_areas,
    label_backlog,
)
from pa_sakha_core.memory.gate import Candidate, FactContent
from pa_sakha_core.memory.store import Sealer, load_facts, remember
from pa_sakha_core.settings import Settings

Sessions = async_sessionmaker[AsyncSession]


class Fake:
    """A model that files as told, or is busy; it keeps the prompts it was sent."""

    def __init__(self, filed: list[dict[str, Any]], busy: bool = False) -> None:
        self.filed, self.busy, self.prompts = filed, busy, list[str]()

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if self.busy:
                raise ModelHTTPError(429, endpoint.model, "every key is resting")
            self.prompts += [
                part.content
                for message in messages
                if isinstance(message, ModelRequest)
                for part in message.parts
                if isinstance(part, UserPromptPart) and isinstance(part.content, str)
            ]
            out = {"facts": self.filed}
            return ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, out)], model_name=endpoint.model
            )

        return FunctionModel(respond, model_name=endpoint.model)


def _runtime(sessions: Sessions, fake: Fake) -> LlmRuntime:
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    return LlmRuntime(Router(load_registry(), settings, fake.model), sessions)


async def _told(sessions: Sessions, keyring: Keyring) -> UUID:
    user = await create_account(sessions, keyring)
    said = (
        ("me", "works at", "Nepa Wholesale", "general"),
        ("me", "fasts on", "Ekadashi", "general"),
        ("me", "name", "Asha", "general"),
        ("me", "likes", "old Hindi films", "interests"),  # filed already: not asked about
        ("Sita", "lives in", "Pokhara", "general"),  # about someone else: never filed
    )
    async with user_session(sessions, user) as db:
        for subject, predicate, value, domain in said:
            content = FactContent(subject=subject, predicate=predicate, value=value, domain=domain)
            candidate = Candidate(
                kind="biographical", content=content, trust="user_direct", confidence=1.0
            )
            await remember(db, keyring, user, candidate, actor="user")
    return user


def test_only_the_facts_that_were_asked_about_are_filed() -> None:
    out = Filing(
        facts=[
            Filed(n=1, about="job", area="work"),
            Filed(n=2, about="unclear"),  # the model could not tell: "other", asked once
            Filed(n=2, about="again", area="money"),  # a number given twice: the first stands
            Filed(n=7, about="not a fact it was given", area="health"),
        ]
    )
    assert filed_areas(out, 3) == {0: "work", 1: "other"}


def test_an_answer_that_leaves_most_of_a_batch_empty_files_only_what_it_placed() -> None:
    def answer(empty: int, count: int) -> Filing:
        listed = [
            {"n": n, "about": "x", "area": None if n <= empty else "work"}
            for n in range(1, count + 1)
        ]
        return Filing.model_validate({"facts": listed})

    # The empty ones wait for the next call, never filed as "other"; the one it placed is
    # filed, so the oldest batch shrinks and does not stop newer facts for good.
    assert filed_areas(answer(17, 18), 18) == {17: "work"}
    assert filed_areas(answer(18, 18), 18) == {}
    assert len(filed_areas(answer(9, 18), 18)) == 18  # half is still an answer
    assert filed_areas(answer(2, 3), 3) == {0: "other", 1: "other", 2: "work"}  # a small batch


async def test_facts_about_the_person_are_filed_and_the_map_shows_them(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _told(sessions, keyring)
    fake = Fake(
        [
            {"n": 1, "about": "employer", "area": "work"},
            {"n": 2, "about": "a fast", "area": "community"},
            {"n": 3, "about": "their name", "area": None},
        ]
    )
    async with user_session(sessions, user) as db:
        before = await db.scalar(select(User.memory_version).where(User.id == user))
    assert await label_areas(_runtime(sessions, fake), sessions, keyring, user) == 3
    (prompt,) = fake.prompts
    assert "1. works at: Nepa Wholesale" in prompt and "3. name: Asha" in prompt
    assert "Pokhara" not in prompt and "old Hindi films" not in prompt
    async with user_session(sessions, user) as db:
        facts = {f.content.value: f for f in await load_facts(Sealer(db, keyring, user), db)}
        lines = {line.area: line for line in await coverage(db, keyring, user)}
        after = await db.scalar(select(User.memory_version).where(User.id == user))
        labelled = list(await db.scalars(select(FactVersion).where(FactVersion.change == "label")))
    assert facts["Nepa Wholesale"].content.domain == "work"
    assert facts["Ekadashi"].content.domain == "community"
    assert facts["Asha"].content.domain == "other"
    assert facts["Pokhara"].content.domain == "general"
    # Filing changes where a fact is counted, not what it says or how far it is trusted.
    assert (facts["Nepa Wholesale"].row.status, facts["Nepa Wholesale"].row.trust) == (
        "active",
        "user_direct",
    )
    assert lines["Work"].state == "told" and lines["Health"].state == "not_seen"
    assert lines["Faith, festivals and community"].says.startswith("1 thing you told me, which")
    assert len(labelled) == 3 and {v.actor for v in labelled} == {"system"}
    assert {(v.registry_version, v.prompt) for v in labelled} == {
        (load_registry().version, prompt_hash(INSTRUCTIONS, *WORDS))
    }  # which registry and which filing instructions wrote the label
    assert before is not None and after is not None and after > before  # retrieval sees it
    # Nothing left to file: no second call.
    assert await label_areas(_runtime(sessions, fake), sessions, keyring, user) == 0
    assert len(fake.prompts) == 1


async def test_a_busy_model_leaves_the_facts_for_the_next_capture(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await _told(sessions, keyring)
    assert await label_areas(_runtime(sessions, Fake([], busy=True)), sessions, keyring, user) == 0
    later = Fake([{"n": 1, "about": "employer", "area": "work"}])
    assert await label_areas(_runtime(sessions, later), sessions, keyring, user) == 1
    again = Fake([{"n": 1, "about": "a fast", "area": "community"}])
    assert await label_areas(_runtime(sessions, again), sessions, keyring, user) == 1
    assert "works at" not in again.prompts[0]  # the two the model skipped were asked again


async def test_the_nightly_pass_files_the_backlog_in_batches_and_stops_when_nothing_moves(
    sessions: Sessions, keyring: Keyring
) -> None:
    user = await create_account(sessions, keyring)
    async with user_session(sessions, user) as db:
        for n in range(45):  # more than two calls' worth, as after an import or a long capture
            content = FactContent(subject="me", predicate=f"client {n}", value=f"Shop {n}")
            candidate = Candidate(
                kind="biographical", content=content, trust="user_direct", confidence=1.0
            )
            await remember(db, keyring, user, candidate, actor="user")
    every = Fake([{"n": n, "about": "a client", "area": "work"} for n in range(1, 21)])
    assert await label_backlog(_runtime(sessions, every), sessions, keyring, user, batches=2) == 40
    assert len(every.prompts) == 2  # the night's calls are bounded
    assert await label_backlog(_runtime(sessions, every), sessions, keyring, user) == 5
    assert len(every.prompts) == 3  # the last five; the look that finds none makes no call
    async with user_session(sessions, user) as db:
        facts = await load_facts(Sealer(db, keyring, user), db)
    assert {f.content.domain for f in facts} == {"work"}

    # A model that returns nothing does not spin the night away.
    async with user_session(sessions, user) as db:
        content = FactContent(subject="me", predicate="name", value="Asha")
        candidate = Candidate(
            kind="biographical", content=content, trust="user_direct", confidence=1.0
        )
        await remember(db, keyring, user, candidate, actor="user")
    silent = Fake([])
    assert await label_backlog(_runtime(sessions, silent), sessions, keyring, user) == 0
    assert len(silent.prompts) == 1
