import asyncio
import base64
import binascii
import os
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo

import httpx2
import pytest
from api_harness import Api
from dbos import DBOS, WorkflowHandleAsync
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api import workflows
from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.workflows import (
    enqueue_extraction,
    find_replays,
    make_ritual,
    replay_extractions,
    ritual_sweep,
)
from pa_sakha_core.chat import keep_exchange, keep_spoken
from pa_sakha_core.crypto import DecryptionError, LocalKeyWrapper
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.events import read_event_text
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import Event, IndexSegment, Item, Message, Task, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.dump import extract
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.memory.retrieve import CACHE
from pa_sakha_core.rituals import run_ritual
from pa_sakha_core.settings import Settings

KTM = "Asia/Kathmandu"
DUMP = "Call Sita didi tomorrow at 9. Idea: a tea stall app."
OUTPUT: dict[str, Any] = {
    "tasks": [
        {"title": "Call Sita didi", "quote": "Call Sita didi tomorrow at 9",
         "due": "2026-09-27T09:00", "person": "Sita didi"},
    ],
    "notes": [{"text": "A tea stall app", "quote": "Idea: a tea stall app"}],
}  # fmt: skip


@dataclass
class DumpApi:
    sessions: async_sessionmaker[AsyncSession]
    api: Api = field(init=False)
    calls: list[str] = field(default_factory=list[str])
    error: str | None = None  # when set, the model raises with this message


def _builder(state: DumpApi) -> Callable[[Endpoint], Model]:
    def build(endpoint: Endpoint) -> Model:
        def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            del messages
            state.calls.append(endpoint.model)
            if state.error:
                raise RuntimeError(state.error)
            # A chat turn (it has tools) only replies; the extraction gets the dump's output.
            reply: dict[str, Any] = {"reply": "Noted.", "cited": []}
            output = reply if info.function_tools else OUTPUT
            return ModelResponse(
                parts=[ToolCallPart(info.output_tools[0].name, output)], model_name=endpoint.model
            )

        return FunctionModel(respond, model_name=endpoint.model)

    return build


@pytest.fixture(scope="module")
async def dumps(
    database_url: str, sessions: async_sessionmaker[AsyncSession]
) -> AsyncIterator[DumpApi]:
    """The API with DBOS running on the test database and a fake extraction model."""
    workos = FakeWorkos()
    settings = Settings(_env_file=None, environment="test", database_url=database_url)  # pyright: ignore[reportCallIssue]
    keyring = Keyring(LocalKeyWrapper(os.urandom(32)))
    state = DumpApi(sessions)
    runtime = LlmRuntime(Router(load_registry(), settings, _builder(state)), sessions)
    app = create_app(settings, sessions=sessions, keyring=keyring, provider=workos, runtime=runtime)
    transport = httpx2.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        state.api = Api(client, workos, app)
        yield state


async def _post(api: Api, headers: dict[str, str], said: str) -> dict[str, Any]:
    response = await api.client.post(
        "/v1/dumps", headers=headers, json={"text": said, "timezone": KTM}
    )
    assert response.status_code == 202, response.text
    return response.json()


async def _settled(api: Api, headers: dict[str, str], dump_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        body = (await api.client.get(f"/v1/dumps/{dump_id}", headers=headers)).json()
        if body["status"] != "queued":
            return body
        await asyncio.sleep(0.2)
    raise AssertionError("extraction never finished")


async def _workflow_store(owner_engine: AsyncEngine) -> bytes:
    """Everything DBOS stored, with base64 values decoded, as one lower-case blob."""
    chunks: list[bytes] = []
    async with owner_engine.connect() as connection:
        tables = await connection.scalars(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'dbos'")
        )
        for table in list(tables):
            rows = await connection.execute(text(f'SELECT * FROM dbos."{table}"'))
            for row in rows:
                for value in row:
                    raw = str(value).encode()
                    chunks.append(raw)
                    try:
                        chunks.append(base64.b64decode(raw, validate=True))
                    except binascii.Error, ValueError:
                        pass
    return b"\n".join(chunks).lower()


async def test_a_dump_is_acknowledged_then_sorted_by_the_workflow(
    dumps: DumpApi, owner_engine: AsyncEngine
) -> None:
    headers = await dumps.api.adult("user_dumper")
    started = time.perf_counter()
    queued = await _post(dumps.api, headers, DUMP)
    hot_path_ms = (time.perf_counter() - started) * 1000
    assert (queued["status"], queued["message"]) == ("queued", "Got it.")
    assert hot_path_ms < 500, hot_path_ms  # budget is 50 ms; generous for shared CI runners
    done = await _settled(dumps.api, headers, queued["id"])
    assert (done["status"], done["message"]) == ("done", "Got it: 1 task, 1 note.")
    by_title = {item["title"]: item for item in done["items"]}
    assert by_title["Call Sita didi"]["person"] == "Sita didi"
    assert by_title["Call Sita didi"]["due_at"] == "2026-09-27T03:15:00Z"
    listed = (await dumps.api.client.get("/v1/items", headers=headers)).json()
    assert {item["title"] for item in listed} == {"Call Sita didi", "A tea stall app"}
    # The sorting was a task row while it ran (report 52 section 4), titled by the words.
    (sorting,) = (await dumps.api.client.get("/v1/tasks", headers=headers)).json()
    assert (sorting["kind"], sorting["status"], sorting["source"]) == ("sort", "done", "chat")
    assert sorting["title"] == DUMP and sorting["finished_at"] is not None
    # It ran on the user's own partition of the memory queue, which then warmed the user's
    # retrieval cache so their next question does not rebuild it.
    user_id = await find_identity(dumps.sessions, PROVIDER, "user_dumper")
    assert user_id is not None
    async with owner_engine.connect() as connection:
        queue, partition = (
            await connection.execute(
                text("SELECT queue_name, queue_partition_key FROM dbos.workflow_status "
                     "WHERE workflow_uuid = :id"),
                {"id": f"extract-{queued['id']}"},
            )
        ).one()  # fmt: skip
    assert (queue, partition) == ("memory", str(user_id))
    async with user_session(dumps.sessions, user_id) as session:
        version = await session.scalar(select(User.memory_version).where(User.id == user_id))
    assert version is not None
    for _ in range(50):  # the dump reads as done a step before the cache is warm
        if CACHE.get(user_id, version) is not None:
            break
        await asyncio.sleep(0.1)
    assert CACHE.get(user_id, version) is not None
    # ... and sealed as the user's index segment, for the processes that do not hold it.
    sealed = None
    for _ in range(50):
        async with user_session(dumps.sessions, user_id) as session:
            sealed = await session.get(IndexSegment, user_id)
        if sealed is not None:
            break
        await asyncio.sleep(0.1)
    assert sealed is not None and sealed.version == version
    # The workflow carried ids only: nothing the user said is in DBOS's tables.
    stored = await _workflow_store(owner_engine)
    assert queued["id"].encode() in stored
    assert b"sita" not in stored and b"tea stall" not in stored

    stranger = await dumps.api.adult("user_stranger")
    other_view = await dumps.api.client.get(f"/v1/dumps/{queued['id']}", headers=stranger)
    assert other_view.status_code == 404
    assert (await dumps.api.client.get("/v1/items", headers=stranger)).json() == []


async def test_the_same_dump_is_never_sorted_twice(dumps: DumpApi) -> None:
    headers = await dumps.api.adult("user_twice")
    queued = await _post(dumps.api, headers, DUMP)
    await _settled(dumps.api, headers, queued["id"])
    before = len(dumps.calls)
    user_id = await find_identity(dumps.sessions, PROVIDER, "user_twice")
    assert user_id is not None
    await enqueue_extraction(user_id, UUID(queued["id"]), KTM)
    await asyncio.sleep(1.5)
    assert len(dumps.calls) == before


async def test_a_capture_sent_again_with_its_id_is_one_capture(dumps: DumpApi) -> None:
    """A client that did not hear back sends the same id again (ADR 0030): one event, one
    sort, the same answer; another person's use of that id is a capture of their own."""
    headers = await dumps.api.adult("user_retrier")
    body = {"text": DUMP, "timezone": KTM, "id": "01999999-0000-7000-8000-000000000001"}
    first = (await dumps.api.client.post("/v1/dumps", headers=headers, json=body)).json()
    again = (await dumps.api.client.post("/v1/dumps", headers=headers, json=body)).json()
    assert again["id"] == first["id"] != body["id"]  # the row id stays the server's
    done = await _settled(dumps.api, headers, first["id"])
    sorted_once = len(dumps.calls)
    later = (await dumps.api.client.post("/v1/dumps", headers=headers, json=body)).json()
    assert (later["id"], later["status"], later["message"]) == (
        first["id"], "done", done["message"],
    )  # fmt: skip
    await asyncio.sleep(1.5)
    assert len(later["items"]) == 2 and len(dumps.calls) == sorted_once
    listed = (await dumps.api.client.get("/v1/items", headers=headers)).json()
    assert len(listed) == 2

    other = await dumps.api.adult("user_other_retrier")
    theirs = (await dumps.api.client.post("/v1/dumps", headers=other, json=body)).json()
    assert theirs["id"] != first["id"] and theirs["status"] == "queued"
    await _settled(dumps.api, other, theirs["id"])  # leave nothing sorting for the next test


async def test_crisis_language_gets_the_fixed_message_and_no_workflow(dumps: DumpApi) -> None:
    headers = await dumps.api.adult("user_crisis")
    before = len(dumps.calls)
    body = await _post(dumps.api, headers, "finish the report. i want to die")
    assert body["status"] == "paused"
    assert "1166" in body["message"] and "988" in body["message"]
    again = (await dumps.api.client.get(f"/v1/dumps/{body['id']}", headers=headers)).json()
    assert again["status"] == "paused" and "1166" in again["message"]
    await asyncio.sleep(1.5)
    assert len(dumps.calls) == before


async def test_a_failing_model_is_recorded_without_its_error_text(
    dumps: DumpApi, owner_engine: AsyncEngine
) -> None:
    headers = await dumps.api.adult("user_failing")
    dumps.error = "provider echoed canary-9d3 back"
    try:
        queued = await _post(dumps.api, headers, "Buy milk")
        failed = await _settled(dumps.api, headers, queued["id"])
    finally:
        dumps.error = None
    assert failed["status"] == "failed"
    assert failed["message"] == "Got it. Saved as you said it."
    assert b"canary-9d3" not in await _workflow_store(owner_engine)


async def test_unknown_time_zones_and_unconfirmed_users_are_refused(dumps: DumpApi) -> None:
    headers = await dumps.api.adult("user_zone")
    bad = await dumps.api.client.post(
        "/v1/dumps", headers=headers, json={"text": "x", "timezone": "Mars/Olympus"}
    )
    assert bad.status_code == 422
    tokens = await dumps.api.sign_in("user_unconfirmed")
    unconfirmed = {"Authorization": f"Bearer {tokens['access_token']}"}
    refused = await dumps.api.client.post(
        "/v1/dumps", headers=unconfirmed, json={"text": "x", "timezone": KTM}
    )
    assert refused.status_code == 403


async def test_a_dump_of_nothing_anyone_can_see_is_refused(dumps: DumpApi) -> None:
    headers = await dumps.api.adult("user_blank")
    unseen = "\u200b\u2060 \U000e0041"  # zero-width characters, a space and a hidden tag
    blank = await dumps.api.client.post(
        "/v1/dumps", headers=headers, json={"text": unseen, "timezone": KTM}
    )
    assert blank.status_code == 422
    chat = await dumps.api.client.post(
        "/v1/chat", headers=headers, json={"text": unseen, "timezone": KTM}
    )
    assert chat.status_code == 422


async def _age(owner_engine: AsyncEngine, dump_id: str, *, failures: int | None = None) -> None:
    """Pretend the last attempt finished an hour ago, as the sweep would later see it."""
    async with owner_engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE extractions SET finished_at = now() - interval '1 hour',"
                " attempts = coalesce(:failures, attempts),"
                " failures = coalesce(:failures, failures) WHERE event_id = :id"
            ),
            {"id": dump_id, "failures": failures},
        )


@pytest.mark.real_clock
async def test_the_sweep_replays_a_failed_dump_once_it_can_succeed(
    dumps: DumpApi, owner_engine: AsyncEngine
) -> None:
    headers = await dumps.api.adult("user_replayed")
    dumps.error = "provider down"
    try:
        queued = await _post(dumps.api, headers, DUMP)
        assert (await _settled(dumps.api, headers, queued["id"]))["status"] == "failed"
    finally:
        dumps.error = None
    assert queued["id"] not in [event for _, event, _, _ in await find_replays()]  # too soon
    await _age(owner_engine, queued["id"])
    assert (UUID(queued["id"]), 2) in [(UUID(e), n) for _, e, _, n in await find_replays()]
    await replay_extractions(datetime.now(UTC), None)
    deadline, body = time.monotonic() + 30, dict[str, Any]()
    while time.monotonic() < deadline:
        body = (await dumps.api.client.get(f"/v1/dumps/{queued['id']}", headers=headers)).json()
        if body["status"] == "done":
            break
        await asyncio.sleep(0.2)
    assert (body["status"], body["message"]) == ("done", "Got it: 1 task, 1 note.")
    assert b"sita" not in await _workflow_store(owner_engine)


async def test_the_sweep_gives_up_after_three_failures(
    dumps: DumpApi, owner_engine: AsyncEngine
) -> None:
    headers = await dumps.api.adult("user_given_up")
    dumps.error = "provider down"
    try:
        queued = await _post(dumps.api, headers, "Buy milk")
        await _settled(dumps.api, headers, queued["id"])
    finally:
        dumps.error = None
    await _age(owner_engine, queued["id"], failures=3)
    assert queued["id"] not in [event for _, event, _, _ in await find_replays()]


async def test_the_sweep_is_scheduled_every_ten_minutes(dumps: DumpApi) -> None:
    del dumps
    schedule = await DBOS.get_schedule_async("replay-extractions")
    assert schedule is not None and schedule["schedule"] == "0 */10 * * * *"


async def test_a_capture_whose_queueing_failed_is_sorted_by_the_replay_sweep(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The capture is committed, then its sorting is queued. When that failed, nothing knew a
    sorting was owed (report 29, L3)."""
    headers = await dumps.api.adult("user_whose_queueing_failed")
    real = workflows.enqueue_extraction

    async def fails(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("the queue was unreachable")

    monkeypatch.setattr(workflows, "enqueue_extraction", fails)
    kept = await _post(dumps.api, headers, DUMP)  # kept all the same, and said so
    assert kept["status"] == "queued"
    monkeypatch.setattr(workflows, "enqueue_extraction", real)
    monkeypatch.setattr(extract, "RETRY_QUEUED_AFTER", timedelta(0))
    user = await find_identity(dumps.sessions, PROVIDER, "user_whose_queueing_failed")
    [(owner, event_id, _, attempt)] = [r for r in await find_replays() if r[0] == str(user)]
    # The first try's own workflow id, so a sort that was queued after all is not queued twice.
    assert event_id == kept["id"] and attempt == 1
    await replay_extractions(datetime.now(UTC), None)
    done = await _settled(dumps.api, headers, event_id)
    assert (owner, done["status"], done["message"]) == (
        str(user),
        "done",
        "Got it: 1 task, 1 note.",
    )


async def _read_stretch(dumps: DumpApi, user: UUID) -> UUID:
    """The capture a sitting of chat became, once its wait is over (replan 2.1)."""
    async with user_session(dumps.sessions, user) as db:
        [message] = await db.scalars(select(Message.id).where(Message.role == "user"))
    wait: WorkflowHandleAsync[str] = await DBOS.retrieve_workflow_async(f"stretch-{message}")
    assert await wait.get_result() == "queued"
    async with user_session(dumps.sessions, user) as db:
        [said] = await db.scalars(select(Event.id).where(Event.source == extract.CHAT))
    return said


async def test_a_chat_message_is_sorted_for_memory_after_its_turn(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chat is a capture surface (A-41): what the person said is read once they have been
    quiet a while, as one stretch (replan 2.1), and only for facts; the tasks it names were
    the turn's to add."""
    monkeypatch.setattr(workflows, "STRETCH_QUIET_S", 1)
    headers = await dumps.api.adult("user_who_chats")
    response = await dumps.api.client.post(
        "/v1/chat", headers=headers, json={"text": DUMP, "timezone": KTM}
    )
    assert response.status_code == 200, response.text
    user = await find_identity(dumps.sessions, PROVIDER, "user_who_chats")
    assert user is not None
    said = await _read_stretch(dumps, user)
    done = await _settled(dumps.api, headers, str(said))
    assert (done["status"], done["message"]) == ("done", "Got it. Nothing to sort out.")
    async with user_session(dumps.sessions, user) as db:
        assert list(await db.scalars(select(Item.id))) == []


async def test_a_sitting_of_chat_is_read_once_after_its_last_message(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each message waits for the person to be quiet; one said later reads the stretch, so the
    earlier wait lets it (replan 2.1)."""
    monkeypatch.setattr(workflows, "STRETCH_QUIET_S", 6)
    headers = await dumps.api.adult("user_who_sits")
    for said in ("I joined Himalayan Bank in March.", "My manager there is Sunita."):
        response = await dumps.api.client.post(
            "/v1/chat", headers=headers, json={"text": said, "timezone": KTM}
        )
        assert response.status_code == 200, response.text
    user = await find_identity(dumps.sessions, PROVIDER, "user_who_sits")
    assert user is not None
    async with user_session(dumps.sessions, user) as db:
        first, last = await db.scalars(
            select(Message.id).where(Message.role == "user").order_by(Message.created_at)
        )
    waits: list[WorkflowHandleAsync[str]] = [
        await DBOS.retrieve_workflow_async(f"stretch-{m}") for m in (first, last)
    ]
    assert [await w.get_result() for w in waits] == ["later", "queued"]
    async with user_session(dumps.sessions, user) as db:
        [said] = await db.scalars(select(Event.id).where(Event.source == extract.CHAT))
        assert dumps.api.app is not None
        text_read = await read_event_text(db, dumps.api.app.state.keyring, said)
    assert text_read == "I joined Himalayan Bank in March.\nMy manager there is Sunita."


async def test_talk_words_a_stopped_process_left_are_read_by_their_wait(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the front answered in Talk is read by the session; when its process stopped first,
    the wait queued with each exchange reads it as Talk's (report 49 section 5.6)."""
    monkeypatch.setattr(workflows, "STRETCH_QUIET_S", 1)
    await dumps.api.adult("user_who_talked")
    user = await find_identity(dumps.sessions, PROVIDER, "user_who_talked")
    assert user is not None and dumps.api.app is not None
    keyring = dumps.api.app.state.keyring
    said = "Mero didi Priya Butwal ma basnuhuncha, unko birthday Mangsir 5 ma ho."
    kept = await keep_exchange(
        dumps.sessions, keyring, user, said, "Ramro! Butwal ta ramro sahar ho.", KTM,
        capture=False,
    )  # fmt: skip
    # The session never read it (its process stopped); the wait does.
    await workflows.enqueue_talk_stretch(user, kept.said_id, KTM)
    wait: WorkflowHandleAsync[str] = await DBOS.retrieve_workflow_async(
        f"talk-stretch-{kept.said_id}"
    )
    assert await wait.get_result() == "queued"
    # Asleep for ten minutes each, on a queue of their own, they never hold a cut-off turn's
    # answer or a deletion behind them.
    status = await DBOS.get_workflow_status_async(f"talk-stretch-{kept.said_id}")
    assert status is not None and status.queue_name == workflows.STRETCH_QUEUE
    async with user_session(dumps.sessions, user) as db:
        [event] = await db.scalars(select(Event.id).where(Event.source == extract.TALK))
        assert await read_event_text(db, keyring, event) == said
    # Read by the session first, the wait finds nothing left.
    again = await keep_exchange(
        dumps.sessions, keyring, user, said, "Ramro.", KTM, capture=False
    )  # fmt: skip
    await keep_spoken(dumps.sessions, keyring, user, KTM)
    await workflows.enqueue_talk_stretch(user, again.said_id, KTM)
    wait = await DBOS.retrieve_workflow_async(f"talk-stretch-{again.said_id}")
    assert await wait.get_result() == "read"


async def test_facts_from_a_chat_are_filed_once_the_person_has_been_quiet(
    dumps: DumpApi, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Filing waits out the minute after the person's last message on a queue of its own, then
    files in their own partition of the memory queue (report 45, I10); asleep in the memory
    queue it would hold one of that queue's eight places."""
    monkeypatch.setattr(workflows, "QUIET_S", 5.0)  # the turn and the sorting take about 3 s
    monkeypatch.setattr(workflows, "STRETCH_QUIET_S", 1)
    headers = await dumps.api.adult("user_who_pauses")
    started = time.monotonic()
    response = await dumps.api.client.post(
        "/v1/chat", headers=headers, json={"text": DUMP, "timezone": KTM}
    )
    assert response.status_code == 200, response.text
    user = await find_identity(dumps.sessions, PROVIDER, "user_who_pauses")
    assert user is not None
    said = await _read_stretch(dumps, user)
    await _settled(dumps.api, headers, str(said))
    for _ in range(50):  # the capture reads as sorted a step before the wait is queued
        if await DBOS.get_workflow_status_async(f"quiet-{said}") is not None:
            break
        await asyncio.sleep(0.1)
    quiet: WorkflowHandleAsync[int] = await DBOS.retrieve_workflow_async(f"quiet-{said}")
    waited = await quiet.get_result()
    await (await DBOS.retrieve_workflow_async(f"file-{said}")).get_result()
    assert 0 < waited <= 5 and time.monotonic() - started >= 4.5
    async with owner_engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT workflow_uuid, queue_name FROM dbos.workflow_status "
                 "WHERE workflow_uuid IN (:quiet, :file)"),
            {"quiet": f"quiet-{said}", "file": f"file-{said}"},
        )  # fmt: skip
        placed = {str(row[0]): str(row[1]) for row in rows}
    assert placed == {f"quiet-{said}": "quiet", f"file-{said}": "memory"}


async def test_consolidation_is_swept_every_fifteen_minutes(dumps: DumpApi) -> None:
    del dumps
    schedule = await DBOS.get_schedule_async("consolidation-sweep")
    assert schedule is not None and schedule["schedule"] == "45 */15 * * * *"


async def _local_now(*, after: int = 0, room: int = 90) -> datetime:
    """The time in Kathmandu, once the day is `after` seconds old and has `room` seconds
    left. These tests set a ritual's time from the clock and then read "today's rituals":
    run across midnight they failed, and the wait is at most a few minutes a day."""
    local = datetime.now(UTC).astimezone(ZoneInfo(KTM))
    into = local.hour * 3600 + local.minute * 60 + local.second
    wait = after - into if into < after else 86_400 - into + after if 86_400 - into < room else 0
    if wait:
        await asyncio.sleep(wait + 1)
        local = datetime.now(UTC).astimezone(ZoneInfo(KTM))
    return local


async def test_the_ritual_sweep_sends_each_ritual_once(dumps: DumpApi) -> None:
    headers = await dumps.api.adult("user_swept")
    local = await _local_now()
    # Two minutes ago, but not before midnight: in the day's first two minutes that would be
    # a time late in the evening, and no ritual would be due.
    start_of_day = local.replace(hour=0, minute=0, second=0)
    morning = max(local - timedelta(minutes=2), start_of_day).time().replace(microsecond=0)
    evening = (local + timedelta(hours=6)).time().replace(microsecond=0)
    settings = {
        "timezone": KTM,
        "morning_at": morning.isoformat(),
        "evening_at": evening.isoformat(),
    }
    assert (
        await dumps.api.client.put("/v1/me/settings", headers=headers, json=settings)
    ).status_code == 200
    for _ in range(2):  # a second sweep, as after a redeploy, must not duplicate
        await ritual_sweep(datetime.now(UTC), None)
    deadline, rituals = time.monotonic() + 30, list[dict[str, Any]]()
    while time.monotonic() < deadline and not rituals:
        rituals = (await dumps.api.client.get("/v1/rituals/today", headers=headers)).json()
        await asyncio.sleep(0.2)
    await asyncio.sleep(1.5)
    rituals = (await dumps.api.client.get("/v1/rituals/today", headers=headers)).json()
    assert [r["kind"] for r in rituals] == ["morning"]
    kinds = [m["kind"] for m in (await dumps.api.client.get("/v1/chat", headers=headers)).json()]
    assert kinds == ["ritual:morning"]


async def test_a_ritual_that_failed_is_made_by_a_later_sweep(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One workflow id for the whole day meant a ritual that failed at seven was never tried
    again: every later sweep was told it was done (report 29, L1). A later slot is a new id,
    and the roster names only what is not made yet."""
    headers = await dumps.api.adult("user_fault_at_seven")
    # A morning two minutes ago that is still today. The evening is six hours on: never due,
    # today or as yesterday's (23:59 was, in the four hours after midnight).
    local = await _local_now(after=121)
    morning = (local - timedelta(minutes=2)).time().replace(microsecond=0)
    evening = (local + timedelta(hours=6)).time().replace(microsecond=0)
    settings = {
        "timezone": KTM,
        "morning_at": morning.isoformat(),
        "evening_at": evening.isoformat(),
    }
    assert (
        await dumps.api.client.put("/v1/me/settings", headers=headers, json=settings)
    ).is_success
    user = await find_identity(dumps.sessions, PROVIDER, "user_fault_at_seven")
    real, tries = run_ritual, list[str]()

    async def faulty(*args: Any, **kwargs: Any) -> Any:
        if args[3] == user:
            tries.append("fault")
            raise DecryptionError("the key service was busy")
        return await real(*args, **kwargs)

    async def today() -> list[str]:
        rituals = (await dumps.api.client.get("/v1/rituals/today", headers=headers)).json()
        return [r["kind"] for r in rituals]

    async def ran(workflow_id: str) -> None:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = await DBOS.get_workflow_status_async(workflow_id)
            if status is not None and status.status in ("SUCCESS", "ERROR"):
                return
            await asyncio.sleep(0.1)
        raise AssertionError(f"{workflow_id} did not finish")

    at = datetime.now(UTC)
    slot, day = int(at.timestamp() // workflows.RETRY_SLOT), local.date().isoformat()
    monkeypatch.setattr(workflows, "run_ritual", faulty)
    await ritual_sweep(at, None)
    await ran(f"ritual-{user}-morning-{day}-{slot}")
    assert tries == ["fault"] and await today() == []
    monkeypatch.setattr(workflows, "run_ritual", real)
    await ritual_sweep(at, None)  # the same slot: the same id, so nothing new is queued
    await asyncio.sleep(0.5)
    assert await today() == []
    await ritual_sweep(at + timedelta(seconds=workflows.RETRY_SLOT), None)
    await ran(f"ritual-{user}-morning-{day}-{slot + 1}")
    assert await today() == ["morning"]
    # Made now, so the roster leaves it out and later sweeps queue nothing for it.
    rituals, _ = await workflows.find_due()
    assert (str(user), "morning", day) not in rituals


async def test_a_ritual_for_shredded_keys_fails_at_once_without_retrying(
    dumps: DumpApi, owner_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A permanent key error must not hold a queue worker through three retries."""
    headers = await dumps.api.adult("user_shredded_midway")
    body = {"timezone": KTM}
    assert (await dumps.api.client.put("/v1/me/settings", headers=headers, json=body)).is_success
    user = await find_identity(dumps.sessions, PROVIDER, "user_shredded_midway")
    assert user is not None
    async with owner_engine.begin() as connection:
        await connection.execute(text("DELETE FROM user_keys WHERE user_id = :u"), {"u": user})
    day = datetime.now(UTC).astimezone(ZoneInfo(KTM)).date().isoformat()
    real, tries = run_ritual, 0

    async def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal tries
        tries += 1
        return await real(*args, **kwargs)

    monkeypatch.setattr(workflows, "run_ritual", counted)
    assert await make_ritual(str(user), "morning", day) is False
    assert tries == 1  # counted, not timed: a slow machine cannot fail or pass this for it


async def test_a_night_that_cannot_open_the_data_fails_at_once(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Eight nights retried 30 s apart on an account whose data cannot be opened held every
    memory slot, and a capture's sorting waited behind them (the gate at 04:00, 2026-11-09)."""
    del dumps  # the workflows' dependencies
    tries = 0

    async def unreadable(*args: Any, **kwargs: Any) -> Any:
        nonlocal tries
        tries += 1
        raise DecryptionError

    monkeypatch.setattr(workflows, "consolidate", unreadable)
    assert await workflows.run_night(str(uuid7()), "2026-11-09") is False
    assert tries == 1


async def test_a_capture_that_cannot_be_opened_is_held_at_once(
    dumps: DumpApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three tries 2 s apart held a memory slot, and the replay sweep sent it again every ten
    minutes; a capture whose keys are gone is held as unreadable, never replayed."""
    del dumps  # the workflows' dependencies
    tries = 0

    async def unreadable(*args: Any, **kwargs: Any) -> Any:
        nonlocal tries
        tries += 1
        raise DecryptionError

    monkeypatch.setattr(workflows, "read_event_text", unreadable)
    assert await workflows.sort_event(str(uuid7()), str(uuid7()), KTM) == "held"
    assert tries == 1


async def test_a_plan_queued_twice_leaves_one_task_row(dumps: DumpApi) -> None:
    """The second queueing of today's plan (a later slot, a redeploy) finds it made and opens
    no task row that the person would see as "held"."""
    headers = await dumps.api.adult("user_plan_queued_twice")
    # Neither ritual due now: with the default 07:30, a ritual sweep between 07:30 and 11:30
    # made the plan itself, and the test's own `make_ritual` found it made.
    local = await _local_now()
    body = {
        "timezone": KTM,
        "morning_at": (local + timedelta(hours=6)).time().replace(microsecond=0).isoformat(),
        "evening_at": (local + timedelta(hours=9)).time().replace(microsecond=0).isoformat(),
    }
    assert (await dumps.api.client.put("/v1/me/settings", headers=headers, json=body)).is_success
    user = await find_identity(dumps.sessions, PROVIDER, "user_plan_queued_twice")
    assert user is not None
    day = datetime.now(UTC).astimezone(ZoneInfo(KTM)).date().isoformat()

    async def plan_rows() -> int:
        async with user_session(dumps.sessions, user) as db:
            return (
                await db.scalar(select(func.count()).select_from(Task).where(Task.kind == "plan"))
                or 0
            )

    assert await make_ritual(str(user), "morning", day) is True
    assert await plan_rows() == 1
    assert await make_ritual(str(user), "morning", day) is False
    assert await plan_rows() == 1
