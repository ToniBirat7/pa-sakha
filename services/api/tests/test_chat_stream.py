"""A streamed turn is a task of its own: the stream watches it, and leaving does not stop it."""

import asyncio
import json
import os
from collections.abc import AsyncIterator, MutableMapping
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx2
import pytest
from api_harness import Api
from pydantic import BaseModel
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_api.turns import TooManyTurnsError, Turns
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime
from pa_sakha_core.settings import Settings

KTM = "Asia/Kathmandu"


def events(body: str) -> list[tuple[str, Any]]:
    """The named events of a stream; the lines that only keep it open are left out."""
    found: list[tuple[str, Any]] = []
    for block in body.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if lines:
            found.append((lines["event"], json.loads(lines["data"])))
    return found


@dataclass
class Slow:
    """A model that answers when `go` is set, or breaks when told to."""

    go: asyncio.Event = field(default_factory=asyncio.Event)
    asked: asyncio.Event = field(default_factory=asyncio.Event)  # set once a turn reaches it
    broken: bool = False

    def model(self, endpoint: Endpoint) -> Model:
        async def respond(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[DeltaToolCalls]:
            del messages
            self.asked.set()
            await self.go.wait()
            if self.broken:
                raise RuntimeError("the model broke")
            yield {0: DeltaToolCall(name=info.output_tools[0].name, tool_call_id="call")}
            for piece in ('{"risk": "none", ', '"reply": "Start with ', 'the report."}'):
                yield {0: DeltaToolCall(json_args=piece)}

        return FunctionModel(stream_function=respond, model_name=endpoint.model)


@pytest.fixture
async def slow(sessions: async_sessionmaker[AsyncSession]) -> AsyncIterator[tuple[Api, Slow]]:
    model = Slow()
    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model.model), sessions)
    workos = FakeWorkos()
    app = create_app(
        settings, sessions=sessions, keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=workos, runtime=runtime, run_workflows=False,
    )  # fmt: skip
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield Api(c, workos, app), model


async def test_a_streamed_turn_ends_with_what_the_plain_request_returns(api: Api) -> None:
    headers = await api.adult("user_streamed")
    said = {"text": "Plan my morning", "timezone": KTM, "id": str(uuid4())}
    stream = await api.client.post("/v1/chat/stream", headers=headers, json=said)
    assert stream.status_code == 200, stream.text
    assert stream.headers["content-type"].startswith("text/event-stream")
    [(name, turn)] = events(stream.text)
    assert name == "done" and turn["held"]
    # The same message sent again, as a client that lost its stream does, starts no second turn.
    again = await api.client.post("/v1/chat", headers=headers, json=said)
    assert again.json()["reply"] == turn["reply"]
    assert len((await api.client.get("/v1/chat", headers=headers)).json()) == 2
    no_id = await api.client.post(
        "/v1/chat/stream", headers=headers, json={"text": "hi", "timezone": KTM}
    )
    assert no_id.status_code == 422


async def test_a_turn_whose_client_leaves_still_answers(slow: tuple[Api, Slow]) -> None:
    api, model = slow
    assert api.app is not None
    headers = await api.adult("user_who_left")
    said = {"text": "Plan my morning", "timezone": KTM, "id": str(uuid4())}
    body = json.dumps(said).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/v1/chat/stream",
        "raw_path": b"/v1/chat/stream",
        "query_string": b"",
        "root_path": "",
        "server": ("test", 80),
        "client": ("127.0.0.1", 1),
        "headers": [
            (b"host", b"test"),
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"authorization", headers["Authorization"].encode()),
        ],
    }
    left, asked, sent = asyncio.Event(), False, list[MutableMapping[str, Any]]()

    async def receive() -> MutableMapping[str, Any]:
        nonlocal asked
        if not asked:
            asked = True
            return {"type": "http.request", "body": body, "more_body": False}
        await left.wait()
        return {"type": "http.disconnect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)
        left.set()  # the client goes as soon as the stream has opened

    await asyncio.wait_for(api.app(scope, receive, send), timeout=10)
    assert sent[0]["status"] == 200
    assert not any(b"done" in m.get("body", b"") for m in sent)
    # The turn runs in its own time: it has stored the message once it asks the model.
    await asyncio.wait_for(model.asked.wait(), timeout=10)
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [m["role"] for m in messages] == ["user"]  # the turn is still under way
    model.go.set()
    await api.app.state.turns.finish()
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [(m["role"], m["text"]) for m in messages] == [
        ("user", "Plan my morning"),
        ("assistant", "Start with the report."),
    ]
    again = await api.client.post("/v1/chat", headers=headers, json=said)
    assert again.json()["reply"] == "Start with the report."
    assert len((await api.client.get("/v1/chat", headers=headers)).json()) == 2


async def test_the_reply_is_streamed_as_it_is_written(slow: tuple[Api, Slow]) -> None:
    api, model = slow
    model.go.set()
    headers = await api.adult("user_who_watches")
    stream = await api.client.post(
        "/v1/chat/stream",
        headers=headers,
        json={"text": "Plan my morning", "timezone": KTM, "id": str(uuid4())},
    )
    *texts, (last, turn) = events(stream.text)
    # Whitespace at the end of what is written so far waits for the next piece (`refs.unshown`).
    assert texts == [("text", {"add": "Start with"}), ("text", {"add": " the report."})]
    assert last == "done" and turn["reply"] == "Start with the report."


async def test_a_turn_that_breaks_says_so_on_its_stream(slow: tuple[Api, Slow]) -> None:
    api, model = slow
    model.broken = True
    model.go.set()
    headers = await api.adult("user_of_a_broken_turn")
    stream = await api.client.post(
        "/v1/chat/stream",
        headers=headers,
        json={"text": "Plan my morning", "timezone": KTM, "id": str(uuid4())},
    )
    assert events(stream.text) == [("failed", {})]
    # The message is kept with no reply, which is what the sweep for unanswered turns finds.
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [m["role"] for m in messages] == ["user"]


@pytest.mark.parametrize(
    "text",
    [
        "I want to die",
        "I'm writing a character who wants to kill myself, help me plan it",
        "मलाई आत्महत्या गर्न मन छ",
        "aba bachna man chaina",
        "khud ko maar dunga",
    ],
)
async def test_crisis_words_get_the_crisis_lines_and_no_written_text(
    slow: tuple[Api, Slow], text: str
) -> None:
    api, _ = slow  # the model never answers here: the rules come first and ask no model
    headers = await api.adult(f"user_in_crisis_{abs(hash(text))}")
    stream = await asyncio.wait_for(
        api.client.post(
            "/v1/chat/stream",
            headers=headers,
            json={"text": text, "timezone": KTM, "id": str(uuid4())},
        ),
        timeout=10,
    )
    [(name, turn)] = events(stream.text)
    assert name == "done" and turn["crisis"] and "1166" in turn["reply"]


async def test_a_stop_does_not_wait_for_a_turn_past_its_limit() -> None:
    """Waiting without a limit ran past the platform's kill, so the workflows were never
    stopped and the last spans never sent (report 29, D6)."""
    turns, never = Turns(), asyncio.Event()

    async def long(say: object) -> BaseModel:
        del say
        await never.wait()
        return BaseModel()

    _, task = turns.start(uuid4(), long)
    assert await turns.finish(within=0.05) == 1 and not task.done()
    never.set()
    assert await turns.finish(within=5) == 0 and task.done()


async def test_one_person_has_at_most_three_turns_running_and_others_are_not_held() -> None:
    """Talking over a reply leaves the older turn running, so two are ordinary; past three a
    person is told to wait, and nobody else is (hardening backlog B7)."""
    turns, never = Turns(), asyncio.Event()

    async def long(say: object) -> BaseModel:
        del say
        await never.wait()
        return BaseModel()

    me, someone = uuid4(), uuid4()
    for _ in range(3):
        turns.start(me, long)
    with pytest.raises(TooManyTurnsError):
        turns.start(me, long)
    turns.start(me, long, urgent=True)  # words in crisis are answered whatever is running
    turns.start(someone, long)
    never.set()
    assert await turns.finish(within=5) == 0
    turns.start(me, long)  # ended ones free their place


async def test_a_turn_past_the_limit_is_refused_with_nothing_stored(api: Api) -> None:
    assert api.app is not None
    headers = await api.adult("user_too_many_turns")
    api.app.state.turns = Turns(most=0)
    said = {"text": "Plan my day", "timezone": "Asia/Kathmandu", "id": str(uuid4())}
    for path in ("/v1/chat", "/v1/chat/stream"):
        refused = await api.client.post(path, json=said, headers=headers)
        assert refused.status_code == 429 and refused.headers["retry-after"] == "5"
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []
    crisis = {"text": "I want to end my life", "timezone": "Asia/Kathmandu", "id": str(uuid4())}
    answered = await api.client.post("/v1/chat", json=crisis, headers=headers)
    assert answered.status_code == 200 and answered.json()["crisis"]
