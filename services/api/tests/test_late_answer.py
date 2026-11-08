"""A chat message held while every model is busy gets its answer later (DBOS running)."""

import asyncio
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid7

import httpx2
import pytest
from api_harness import Api
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from workos_fake import FakeWorkos

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_core.chat import GAVE_UP, LOST, UNANSWERED_AFTER, MessageContent, cut_off
from pa_sakha_core.chat import _store as store_message  # pyright: ignore[reportPrivateUsage]
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings
from pa_sakha_core.turn import lock_key, process, run_as

KTM = "Asia/Kathmandu"
Sessions = async_sessionmaker[AsyncSession]


@dataclass
class Busy:
    """Every model answers 429 until `free` is set."""

    free: bool = False

    def model(self, endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            if not self.free:
                raise ModelHTTPError(429, endpoint.model, "every key is resting")
            reply = {"reply": "Start with the report."}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, reply)])

        return FunctionModel(respond, model_name=endpoint.model)


@pytest.fixture(scope="module")
async def later(database_url: str, sessions: Sessions) -> AsyncIterator[tuple[Api, Busy]]:
    saved = workflows.LATE_EVERY
    workflows.LATE_EVERY = 0.2
    busy = Busy()
    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, busy.model), sessions)
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    workos = FakeWorkos()
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos,
                     runtime=runtime)  # fmt: skip
    transport = httpx2.ASGITransport(app=app)
    try:
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            yield Api(client, workos, app), busy
    finally:
        workflows.LATE_EVERY = saved


async def test_a_busy_turn_is_answered_when_a_model_is_free(later: tuple[Api, Busy]) -> None:
    api, busy = later
    headers = await api.adult("user_kept_waiting")
    turn = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "Plan my morning", "timezone": KTM}
    )
    assert turn.json()["held"]
    busy.free = True
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        if any(m["kind"] == "chat:late" for m in messages):
            break
        await asyncio.sleep(0.2)
    assert [m["kind"] for m in messages] == ["chat", "held", "chat:late"]
    assert messages[-1]["text"] == "Start with the report."


async def test_a_held_message_whose_tries_run_out_is_told_so(
    later: tuple[Api, Busy], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A-109: the late answer gives up after its tries, and says so rather than nothing."""
    api, busy = later
    busy.free = False
    monkeypatch.setattr(workflows, "LATE_TRIES", 1)
    monkeypatch.setattr(workflows, "HELD_FOR", timedelta(0))
    headers = await api.adult("user_given_up_on")
    turn = await api.client.post(
        "/v1/chat", headers=headers, json={"text": "Plan my evening", "timezone": KTM}
    )
    assert turn.json()["held"]
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline and len(messages) < 3:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        await asyncio.sleep(0.2)
    assert [m["kind"] for m in messages] == ["chat", "held", "chat:late"]
    assert messages[-1]["text"] == GAVE_UP


@pytest.mark.real_clock
async def test_a_message_left_unanswered_by_a_crash_is_found_and_answered_once(
    later: tuple[Api, Busy], sessions: Sessions
) -> None:
    api, busy = later
    busy.free = True
    headers = await api.adult("user_cut_short")
    user = await find_identity(sessions, PROVIDER, "user_cut_short")
    assert user is not None and api.app is not None
    keyring: Keyring = api.app.state.keyring
    # What a crash leaves behind: the person's message stored, and no reply.
    said = datetime.now(UTC) - UNANSWERED_AFTER - timedelta(seconds=30)
    async with user_session(sessions, user) as db:
        await store_message(db, keyring, user, "user", MessageContent(text="Plan my day"), at=said)
    # Two sweeps at once, as two instances would run them: one answer.
    await asyncio.gather(
        workflows.unanswered_sweep(datetime.now(UTC), None),
        workflows.unanswered_sweep(datetime.now(UTC), None),
    )
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        if any(m["kind"] == "chat:late" for m in messages):
            break
        await asyncio.sleep(0.2)
    await asyncio.sleep(1.0)  # room for a second answer, if one were coming
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [(m["role"], m["kind"]) for m in messages] == [
        ("user", "chat"),
        ("assistant", "chat:late"),
    ]
    assert messages[-1]["text"] == "Start with the report."
    # A message the person has only just sent is left to the request that is answering it.
    async with user_session(sessions, user) as db:
        await store_message(
            db, keyring, user, "user", MessageContent(text="And tomorrow?"),
            at=datetime.now(UTC),
        )  # fmt: skip
    await workflows.unanswered_sweep(datetime.now(UTC), None)
    await asyncio.sleep(1.0)
    assert len((await api.client.get("/v1/chat", headers=headers)).json()) == 3


@pytest.mark.real_clock
async def test_a_message_a_task_owns_never_stops_the_sweep_for_the_others(
    later: tuple[Api, Busy], sessions: Sessions
) -> None:
    """A task runs under its message's id, as the sweep's answer does; DBOS refuses an id
    that names another workflow, so that refusal is the task's claim, and the messages after
    it in the sweep are still answered."""
    api, busy = later
    busy.free = True
    assert api.app is not None
    keyring: Keyring = api.app.state.keyring
    said = datetime.now(UTC) - UNANSWERED_AFTER - timedelta(seconds=30)
    people: list[tuple[dict[str, str], UUID, UUID]] = []
    for n, subject in enumerate(("user_task_owned", "user_after_the_task")):
        headers = await api.adult(subject)
        user = await find_identity(sessions, PROVIDER, subject)
        assert user is not None
        async with user_session(sessions, user) as db:
            message = await store_message(
                db, keyring, user, "user", MessageContent(text="Plan my day"),
                at=said + timedelta(seconds=n),
            )  # fmt: skip
        people.append((headers, user, message))
    _, owner, owned = people[0]
    await workflows.enqueue_task(owner, uuid7(), owned, KTM)  # a task with nothing to do
    await workflows.unanswered_sweep(datetime.now(UTC), None)
    headers = people[1][0]
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline and len(messages) < 2:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        await asyncio.sleep(0.2)
    assert [m["kind"] for m in messages] == ["chat", "chat:late"]


@pytest.mark.real_clock
async def test_a_lost_message_that_still_cannot_be_answered_is_said_to_be_lost(
    later: tuple[Api, Busy], sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The workflow for a message runs once, so it must end with something said."""
    api, busy = later
    busy.free = False  # every model stays busy through every try
    monkeypatch.setattr(workflows, "LATE_TRIES", 1)
    headers = await api.adult("user_never_answered")
    user = await find_identity(sessions, PROVIDER, "user_never_answered")
    assert user is not None and api.app is not None
    keyring: Keyring = api.app.state.keyring
    said = datetime.now(UTC) - UNANSWERED_AFTER - timedelta(seconds=30)
    async with user_session(sessions, user) as db:
        await store_message(db, keyring, user, "user", MessageContent(text="Plan my day"), at=said)
    await workflows.unanswered_sweep(datetime.now(UTC), None)
    deadline = time.monotonic() + 20
    messages: list[dict[str, str]] = []
    while time.monotonic() < deadline and len(messages) < 2:
        messages = (await api.client.get("/v1/chat", headers=headers)).json()
        await asyncio.sleep(0.2)
    assert [m["text"] for m in messages] == ["Plan my day", LOST]


async def test_a_message_left_by_a_dead_process_is_answered_at_the_next_look(
    later: tuple[Api, Busy], sessions: Sessions, database_url: str
) -> None:
    """The sweep waits five minutes, since a turn may still be running. A message names the
    process that took it, and a process that is gone is running nothing (report 28 section
    12.5): the person who only reads the conversation has the answer within a look."""
    api, busy = later
    busy.free = True
    assert api.app is not None
    keyring: Keyring = api.app.state.keyring
    here = process()
    alive = workflows._alive  # pyright: ignore[reportPrivateUsage]
    assert here is not None and alive is not None

    async def left_by(taker: str, subject: str) -> tuple[dict[str, str], UUID]:
        headers = await api.adult(subject)
        user = await find_identity(sessions, PROVIDER, subject)
        assert user is not None
        run_as(taker)
        try:
            async with user_session(sessions, user) as db:
                await store_message(
                    db, keyring, user, "user", MessageContent(text="Plan my day"),
                    at=datetime.now(UTC),
                )  # fmt: skip
        finally:
            run_as(here)
        return headers, user

    async def queued() -> set[UUID]:
        # Of these two people only: the suite shares a database, and a turn another test
        # broke is found by the same look.
        await workflows.answer_cut_off(alive)
        found = await cut_off(sessions, here)
        gone = await alive.dead({one.taken_by for one in found})
        return {one.user_id for one in found if one.taken_by in gone} & {dead_user, live_user}

    dead, dead_user = await left_by("a-process-that-died", "user_of_a_dead_process")
    living, live_user = await left_by("a-process-that-lives", "user_of_a_live_process")
    locks = create_async_engine(database_url, poolclass=NullPool)
    async with locks.connect() as held:
        await held.execute(select(func.pg_advisory_lock(lock_key("a-process-that-lives"))))
        assert await queued() == {dead_user}
        assert await queued() == {dead_user}  # queued once, under one id
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            messages = (await api.client.get("/v1/chat", headers=dead)).json()
            if any(m["kind"] == "chat:late" for m in messages):
                break
            await asyncio.sleep(0.2)
        await asyncio.sleep(1.0)  # room for a second answer, if one were coming
        messages = (await api.client.get("/v1/chat", headers=dead)).json()
        assert [(m["role"], m["kind"]) for m in messages] == [
            ("user", "chat"),
            ("assistant", "chat:late"),
        ]
        # The other one's process holds its lock: its turn may be running, and is left.
        messages = (await api.client.get("/v1/chat", headers=living)).json()
        assert [m["role"] for m in messages] == ["user"]
        assert await queued() == set()
    await locks.dispose()
