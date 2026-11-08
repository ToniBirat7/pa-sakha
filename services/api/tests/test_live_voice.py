"""The live voice socket (docs/architecture/live-voice.md): served by uvicorn on a free port,
since the ASGI test transport carries no WebSocket."""

import asyncio
import json
import os
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any
from uuid import uuid4

import httpx2
import pytest
import uvicorn
from api_harness import Api
from fastapi import FastAPI
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed
from workos_fake import FakeWorkos

from pa_sakha_api.app import create_app
from pa_sakha_api.auth import PROVIDER
from pa_sakha_api.routes.live import STRETCH_FRAMES, wav
from pa_sakha_api.turns import Turns
from pa_sakha_core.crypto import LocalKeyWrapper
from pa_sakha_core.db.accounts import find_identity
from pa_sakha_core.db.keyring import Keyring
from pa_sakha_core.db.models import ModelCall, User
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Endpoint, load_registry
from pa_sakha_core.llm.router import Router
from pa_sakha_core.llm.runtime import LlmRuntime, MeteredCall
from pa_sakha_core.settings import Settings
from pa_sakha_core.speech import Heard, NotHeardError

KTM = "Asia/Kathmandu"
SPOKEN = [bytes([n]) * 3200 for n in range(1, 4)]  # three 100 ms frames of PCM


@asynccontextmanager
async def serving(app: FastAPI) -> AsyncGenerator[str]:
    """The app (its lifespan already entered by the fixture) on a free local port."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110 - uvicorn offers no event to wait on
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield f"ws://127.0.0.1:{port}/v1/voice/live"
    finally:
        server.should_exit = True
        await task


def hears(app: FastAPI, text: str) -> list[tuple[bytes, str]]:
    """A fake listener that hears `text`; returns what it was given."""
    given: list[tuple[bytes, str]] = []

    async def transcribe(audio: bytes, kind: str) -> Heard:
        given.append((audio, kind))
        return Heard(
            text=text, language="nepali", seconds=0.3,
            call=MeteredCall(
                tier="stt", endpoint="whisper", model="whisper-large-v3", input_tokens=0,
                cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
                cost_usd=Decimal("0.0001"), fallback=False, zdr=True,
            ),
        )  # fmt: skip

    app.state.transcribe = transcribe
    return given


def frame(number: int, pcm: bytes) -> bytes:
    return number.to_bytes(4, "big") + pcm


async def got(socket: ClientConnection) -> dict[str, Any]:
    return json.loads(await asyncio.wait_for(socket.recv(), 10))


async def until(socket: ClientConnection, kind: str) -> dict[str, Any]:
    while (message := await got(socket))["type"] != kind:
        pass
    return message


async def opened(url: str, headers: dict[str, str]) -> ClientConnection:
    socket = await connect(url, additional_headers=headers)
    await socket.send(json.dumps({"type": "hello", "timezone": KTM}))
    assert await got(socket) == {"type": "ready"}
    return socket


async def test_speech_sent_while_it_is_said_is_heard_and_takes_the_turn(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    assert api.app is not None
    headers = await api.adult("user_live")
    given = hears(api.app, "Bholi bihana Sita lai phone garnu chha")
    said = str(uuid4())
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n in (0, 2, 1, 2):  # out of order, and one sent twice as after a reconnect
            await socket.send(frame(n, SPOKEN[n]))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": True}))
        words = await got(socket)
        assert words == {
            "type": "words", "id": said, "text": "Bholi bihana Sita lai phone garnu chha",
            "language": "nepali",
        }  # fmt: skip
        done = await until(socket, "done")
        assert done["turn"]["held"]  # no model key in tests: held, as a typed turn is
        assert done["id"] == said  # the reply names its turn
        await socket.close()
    # The listener got the frames in order as one WAV, and nothing else.
    assert given == [(wav(b"".join(SPOKEN)), "audio/wav")]
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert messages[0]["text"] == "Bholi bihana Sita lai phone garnu chha"
    identity = await find_identity(sessions, PROVIDER, "user_live")
    assert identity is not None
    async with user_session(sessions, identity) as db:
        calls = (await db.scalars(select(ModelCall).where(ModelCall.tier == "stt"))).all()
    assert [c.endpoint for c in calls] == ["whisper"]


async def test_a_missing_frame_is_asked_for_and_words_alone_answer_a_card(api: Api) -> None:
    assert api.app is not None
    headers = await api.adult("user_live_card")
    hears(api.app, "The dentist on Tuesday")
    said = str(uuid4())
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        await socket.send(json.dumps({"type": "start", "id": said}))
        await socket.send(frame(0, SPOKEN[0]))
        await socket.send(frame(2, SPOKEN[2]))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": False}))
        assert await got(socket) == {"type": "missing", "frames": [1]}
        await socket.send(frame(1, SPOKEN[1]))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": False}))
        assert (await got(socket))["text"] == "The dentist on Tuesday"
        # Words that chose nothing on the card go on as a message of their own.
        await socket.send(json.dumps({"type": "say", "id": said, "text": "Something else"}))
        assert (await until(socket, "done"))["turn"]["held"]
        await socket.close()
    messages = (await api.client.get("/v1/chat", headers=headers)).json()
    assert [m["text"] for m in messages if m["role"] == "user"] == ["Something else"]


async def test_a_socket_lost_mid_utterance_loses_nothing_and_answers_once(api: Api) -> None:
    assert api.app is not None
    headers = await api.adult("user_live_again")
    given = hears(api.app, "Pay rent on Friday")
    said = str(uuid4())
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        await socket.send(json.dumps({"type": "start", "id": said}))
        await socket.send(frame(0, SPOKEN[0]))
        await socket.close()  # the connection drops before the end
        socket = await opened(url, headers)
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n, pcm in enumerate(SPOKEN):  # the device kept every frame and sends them again
            await socket.send(frame(n, pcm))
        await socket.send(json.dumps({"type": "end", "frames": 3}))
        first = await until(socket, "done")
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n, pcm in enumerate(SPOKEN):
            await socket.send(frame(n, pcm))
        await socket.send(json.dumps({"type": "end", "frames": 3}))
        again = await until(socket, "done")
        await socket.close()
    assert again["turn"]["reply"] == first["turn"]["reply"]
    assert all(audio == wav(b"".join(SPOKEN)) for audio, _ in given)
    assert len((await api.client.get("/v1/chat", headers=headers)).json()) == 2


async def test_the_socket_is_refused_as_the_routes_are(api: Api) -> None:
    assert api.app is not None
    hears(api.app, "anything")
    signed_in = await api.sign_in("user_live_child")
    child = {"Authorization": f"Bearer {signed_in['access_token']}"}
    adult = await api.adult("user_live_refused")

    async def closed(headers: dict[str, str], first: str | None = None) -> int:
        async with connect(url, additional_headers=headers) as socket:
            if first is not None:
                await socket.send(first)
            with pytest.raises(ConnectionClosed) as ended:
                await socket.recv()
        assert ended.value.rcvd is not None
        return ended.value.rcvd.code

    async with serving(api.app) as url:
        assert await closed({}) == 4403  # neither a token nor the web app's origin
        assert await closed({"Origin": "http://localhost:5173"}) == 4401  # no cookie
        assert await closed({"Authorization": "Bearer nonsense"}) == 4401
        # A page on another site has the person's cookie but not the web app's origin.
        assert await closed({"Origin": "https://evil.example"}) == 4403
        assert await closed(child) == 4403  # no 18+ confirmation yet (ADR 0011)
        assert await closed(adult, json.dumps({"type": "hello", "timezone": "Nowhere"})) == 1008
        socket = await opened(url, adult)
        await socket.send(json.dumps({"type": "start", "id": str(uuid4())}))
        for n in range(3300):  # past 10 MB of audio, five and a half minutes
            await socket.send(frame(n, b"\x00" * 3200))
        assert (await got(socket))["status"] == 413
        await socket.send(json.dumps({"type": "end", "frames": 1}))
        assert (await got(socket))["status"] == 422  # the refused utterance is gone
        await socket.send("not json")
        assert (await got(socket))["status"] == 422
        await socket.close()


async def test_a_reply_is_sent_as_it_is_written(sessions: async_sessionmaker[AsyncSession]) -> None:
    def model(endpoint: Endpoint) -> Model:
        async def respond(
            messages: list[ModelMessage], info: AgentInfo
        ) -> AsyncIterator[DeltaToolCalls]:
            del messages
            yield {0: DeltaToolCall(name=info.output_tools[0].name, tool_call_id="call")}
            for piece in ('{"risk": "none", ', '"reply": "Start with ', 'the report."}'):
                yield {0: DeltaToolCall(json_args=piece)}

        return FunctionModel(stream_function=respond, model_name=endpoint.model)

    settings = Settings(_env_file=None, environment="test")  # pyright: ignore[reportCallIssue]
    runtime = LlmRuntime(Router(load_registry(), settings, model), sessions)
    workos = FakeWorkos()
    app = create_app(
        settings, sessions=sessions, keyring=Keyring(LocalKeyWrapper(os.urandom(32))),
        provider=workos, runtime=runtime, run_workflows=False,
    )  # fmt: skip
    async with (
        app.router.lifespan_context(app),
        httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://test") as c,
    ):
        headers = await Api(c, workos, app).adult("user_live_written")
        hears(app, "What first?")
        async with serving(app) as url:
            socket = await opened(url, headers)
            await socket.send(json.dumps({"type": "start", "id": str(uuid4())}))
            await socket.send(frame(0, SPOKEN[0]))
            await socket.send(json.dumps({"type": "end", "frames": 1}))
            assert (await got(socket))["type"] == "words"
            pieces: list[str] = []
            while (message := await got(socket))["type"] != "done":
                if message["type"] == "text":
                    pieces.append(message["add"])
            await socket.close()
    assert "".join(pieces) == "Start with the report."
    assert message["turn"]["reply"] == "Start with the report."


async def test_words_heard_at_a_pause_are_used_when_nothing_follows(api: Api) -> None:
    """The clip routes' early words (A28): what was said by the first pause is heard while the
    silence is waited out, and the end needs no second hearing unless more was said."""
    assert api.app is not None
    headers = await api.adult("user_live_pause")
    given = hears(api.app, "Call Sita")
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        said = str(uuid4())
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n in range(2):
            await socket.send(frame(n, SPOKEN[n]))
        await socket.send(json.dumps({"type": "peek", "frames": 2}))
        assert await got(socket) == {"type": "early", "id": said, "text": "Call Sita"}
        await socket.send(json.dumps({"type": "end", "frames": 2, "turn": False}))
        assert (await got(socket))["text"] == "Call Sita"
        assert len(given) == 1  # heard once
        # More was said after the pause: the whole utterance is heard at the end.
        await socket.send(json.dumps({"type": "start", "id": str(uuid4())}))
        for n in range(2):
            await socket.send(frame(n, SPOKEN[n]))
        await socket.send(json.dumps({"type": "peek", "frames": 2}))
        assert (await got(socket))["type"] == "early"
        await socket.send(frame(2, SPOKEN[2]))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": False}))
        assert (await got(socket))["type"] == "words"
        # The silence after the pause streamed as well, and the device says nothing was said
        # after its peek: the peek's words stand for the whole, with no second hearing.
        await socket.send(json.dumps({"type": "start", "id": str(uuid4())}))
        for n in range(2):
            await socket.send(frame(n, SPOKEN[n]))
        await socket.send(json.dumps({"type": "peek", "frames": 2}))
        assert (await got(socket))["type"] == "early"
        await socket.send(frame(2, bytes(len(SPOKEN[2]))))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": False, "peeked": 2}))
        assert (await got(socket))["text"] == "Call Sita"
        await socket.close()
    assert [audio for audio, _ in given[1:]] == [
        wav(b"".join(SPOKEN[:2])),
        wav(b"".join(SPOKEN)),
        wav(b"".join(SPOKEN[:2])),
    ]


def heard_by_length(app: FastAPI, fail_first: bool = False) -> list[int]:
    """A fake listener that hears "<n> frames" for a WAV of n frames; returns the lengths it
    was given. With `fail_first` its first hearing fails, as a slow Gemini and Whisper do."""
    given: list[int] = []

    async def transcribe(audio: bytes, kind: str) -> Heard:
        frames = (len(audio) - 44) // 3200
        given.append(frames)
        if fail_first and len(given) == 1:
            raise NotHeardError("no listener answered")
        return Heard(
            text=f"{frames} frames", language="english" if frames > 50 else "nepali",
            seconds=frames / 10,
            call=MeteredCall(
                tier="stt", endpoint="whisper", model="whisper-large-v3", input_tokens=0,
                cache_read_tokens=0, cache_write_tokens=0, output_tokens=0,
                cost_usd=Decimal("0.0001"), fallback=False, zdr=True,
            ),
        )  # fmt: skip

    app.state.transcribe = transcribe
    return given


async def test_a_long_dump_is_heard_a_stretch_at_a_time_and_joined(api: Api) -> None:
    """A pause 20 s after the last cut ends a stretch, heard at once while the person goes on;
    the end hears only what came after it, so a dump of minutes is never one hearing."""
    assert api.app is not None
    headers = await api.adult("user_live_dump")
    given = heard_by_length(api.app)
    pcm = bytes(3200)
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        said = str(uuid4())
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n in range(STRETCH_FRAMES + 30):
            await socket.send(frame(n, pcm))
        await socket.send(json.dumps({"type": "peek", "frames": 30}))  # short: a head start
        await socket.send(json.dumps({"type": "peek", "frames": STRETCH_FRAMES + 10}))  # a cut
        for n in range(STRETCH_FRAMES + 30, STRETCH_FRAMES + 70):
            await socket.send(frame(n, pcm))
        await socket.send(json.dumps({"type": "end", "frames": STRETCH_FRAMES + 70}))
        words = await until(socket, "words")
        await socket.close()
    assert words["text"] == f"{STRETCH_FRAMES + 10} frames 60 frames"
    assert words["language"] == "english"  # the longest stretch's
    # The short peek was dropped by the cut; the stretch and the tail were heard once each.
    assert given[-2:] == [STRETCH_FRAMES + 10, 60]


async def test_a_stretch_that_failed_is_heard_again_at_the_end(api: Api) -> None:
    assert api.app is not None
    headers = await api.adult("user_live_dump_again")
    given = heard_by_length(api.app, fail_first=True)
    pcm = bytes(3200)
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        await socket.send(json.dumps({"type": "start", "id": str(uuid4())}))
        for n in range(STRETCH_FRAMES + 5):
            await socket.send(frame(n, pcm))
        await socket.send(json.dumps({"type": "peek", "frames": STRETCH_FRAMES}))
        await socket.send(json.dumps({"type": "end", "frames": STRETCH_FRAMES + 5, "turn": False}))
        words = await until(socket, "words")
        await socket.close()
    assert words["text"] == f"{STRETCH_FRAMES} frames 5 frames"
    assert sorted(given) == sorted([STRETCH_FRAMES, STRETCH_FRAMES, 5])


async def test_the_socket_is_read_while_an_utterance_is_heard(api: Api) -> None:
    """A hearing takes seconds: meanwhile a ping is answered, so the device can tell a slow
    listener from a socket gone half open, and a new utterance replaces the one being heard."""
    assert api.app is not None
    headers = await api.adult("user_live_ping")
    release = asyncio.Event()
    given = hears(api.app, "Call Sita")
    quick = api.app.state.transcribe

    async def slow(audio: bytes, kind: str) -> Heard:
        await release.wait()
        return await quick(audio, kind)

    api.app.state.transcribe = slow
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        first, second = str(uuid4()), str(uuid4())
        await socket.send(json.dumps({"type": "start", "id": first}))
        await socket.send(frame(0, SPOKEN[0]))
        await socket.send(json.dumps({"type": "end", "frames": 1, "turn": False}))
        await socket.send(json.dumps({"type": "ping"}))
        assert await got(socket) == {"type": "pong"}  # before the words, which are held
        await socket.send(json.dumps({"type": "start", "id": second}))
        await socket.send(frame(0, SPOKEN[1]))
        await socket.send(json.dumps({"type": "end", "frames": 1, "turn": False}))
        await asyncio.sleep(0.05)
        release.set()
        assert await got(socket) == {
            "type": "words",
            "id": second,
            "text": "Call Sita",
            "language": "nepali",
        }
        await socket.close()
    assert [audio for audio, _ in given] == [wav(SPOKEN[1])]  # the first was given up


async def test_a_person_holds_three_sockets_at_most_and_a_turn_past_the_limit_says_so(
    api: Api,
) -> None:
    """A client gone wrong cannot open sockets without end, nor run turns without end; the
    device falls back to the clip routes on 4429 (hardening backlog B7)."""
    assert api.app is not None
    headers = await api.adult("user_live_many")
    async with serving(api.app) as url:
        held = [await opened(url, headers) for _ in range(3)]
        extra = await connect(url, additional_headers=headers)
        await extra.send(json.dumps({"type": "hello", "timezone": KTM}))
        with pytest.raises(ConnectionClosed) as closed:
            await got(extra)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 4429
        await held.pop().close()
        await asyncio.sleep(0.1)
        again = await opened(url, headers)  # a place freed by one closed
        api.app.state.turns = Turns(most=0)
        said = str(uuid4())
        await again.send(json.dumps({"type": "say", "id": said, "text": "Plan my day"}))
        refused = await got(again)
        assert refused["type"] == "error" and refused["status"] == 429 and refused["id"] == said
        for socket in [*held, again]:
            await socket.close()
    assert (await api.client.get("/v1/chat", headers=headers)).json() == []


async def test_a_socket_is_closed_when_its_person_is_restricted_after_it_opened(
    api: Api, sessions: async_sessionmaker[AsyncSession]
) -> None:
    """A minor signal (`restricted_at`) refuses every request at once; a socket opened before
    it takes no more turns either, and nothing more is heard (ADR 0011)."""
    assert api.app is not None
    headers = await api.adult("user_live_restricted")
    given = hears(api.app, "Bholi school jaanu chha")
    identity = await find_identity(sessions, PROVIDER, "user_live_restricted")
    assert identity is not None
    said = str(uuid4())
    async with serving(api.app) as url:
        socket = await opened(url, headers)
        async with user_session(sessions, identity) as db:
            await db.execute(
                update(User).where(User.id == identity).values(restricted_at=func.now())
            )
        await socket.send(json.dumps({"type": "start", "id": said}))
        for n in range(3):
            await socket.send(frame(n, SPOKEN[n]))
        await socket.send(json.dumps({"type": "end", "frames": 3, "turn": True}))
        with pytest.raises(ConnectionClosed) as closed:
            await got(socket)
        assert closed.value.rcvd is not None and closed.value.rcvd.code == 4403
    assert given == []
