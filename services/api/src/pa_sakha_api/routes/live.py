"""Live voice (docs/architecture/live-voice.md, report 43 step 2): the device streams the
microphone while the person speaks, so nothing is uploaded after they stop. The words are
heard by the same listeners as a clip, and they take the same turn; only the transport is new.
The audio is held for one utterance and never stored."""

import asyncio
import struct
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from pa_sakha_api.deps import Principal, Said, socket_principal
from pa_sakha_api.routes.chat import run_turn
from pa_sakha_api.turns import Ended, Turns
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_core.speech import MAX_BYTES, NoListenerError, NotHeardError, listen

router = APIRouter(tags=["voice"])

RATE = 16_000  # Hz, mono, 16-bit little-endian
HEAD = 4  # bytes of big-endian frame number before each frame's audio
MOST_FRAMES = 10_000  # 100 ms frames are 650 for the longest utterance; smaller ones fit too
POLICY = 1008  # the close code for a first message that is not `hello`


class Hello(BaseModel):
    type: Literal["hello"]
    timezone: str


class Start(BaseModel):
    type: Literal["start"]
    id: UUID


class End(BaseModel):
    type: Literal["end"]
    frames: int = Field(ge=1, le=MOST_FRAMES)
    turn: bool = True


class SayIn(BaseModel):
    type: Literal["say"]
    id: UUID
    text: Said = Field(min_length=1, max_length=8_000)


Incoming = TypeAdapter[Start | End | SayIn](
    Annotated[Start | End | SayIn, Field(discriminator="type")]
)


def wav(pcm: bytes) -> bytes:
    """The utterance as a WAV file, which every listener takes."""
    fmt = struct.pack("<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16)  # PCM, mono, rate, bytes/s, 16-bit
    head = struct.pack("<4sI4s4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16)
    return head + fmt + struct.pack("<4sI", b"data", len(pcm)) + pcm


@dataclass
class Utterance:
    id: UUID
    frames: dict[int, bytes] = field(default_factory=dict[int, bytes])
    size: int = 0


class Talk:
    """One socket's conversation: at most one utterance being heard and one reply being sent."""

    def __init__(self, socket: WebSocket, principal: Principal, timezone: str) -> None:
        self._socket, self._principal, self._timezone = socket, principal, timezone
        self._utterance: Utterance | None = None
        self._reply: asyncio.Task[None] | None = None
        self._sending = asyncio.Lock()

    async def run(self) -> None:
        try:
            while True:
                message = await self._socket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                if (data := message.get("bytes")) is not None:
                    await self._frame(data)
                elif (text := message.get("text")) is not None:
                    await self._take(text)
        except WebSocketDisconnect:
            return
        finally:
            # The turn runs to its end and stores its reply; only the sending stops.
            if self._reply is not None:
                self._reply.cancel()
            self._utterance = None

    async def _send(self, message: dict[str, Any]) -> None:
        async with self._sending:
            await self._socket.send_json(message)

    async def _refuse(self, status: int, detail: str) -> None:
        await self._send({"type": "error", "status": status, "detail": detail})

    async def _take(self, text: str) -> None:
        try:
            incoming = Incoming.validate_json(text)
        except ValidationError:
            await self._refuse(422, "not a message this route takes")
            return
        match incoming:
            case Start(id=id):
                self._utterance = Utterance(id)
            case End():
                await self._end(incoming)
            case SayIn(id=id, text=words):
                self._answer(id, words)

    async def _frame(self, data: bytes) -> None:
        utterance = self._utterance
        if utterance is None or len(data) <= HEAD:
            return
        number = int.from_bytes(data[:HEAD], "big")
        if number >= MOST_FRAMES or number in utterance.frames:
            return  # a frame sent again after a reconnect is already here
        utterance.size += len(data) - HEAD
        if utterance.size > MAX_BYTES:
            self._utterance = None
            await self._refuse(413, "the utterance is over 2 MB")
            return
        utterance.frames[number] = data[HEAD:]

    async def _end(self, end: End) -> None:
        utterance = self._utterance
        if utterance is None:
            await self._refuse(422, "no utterance was started")
            return
        missing = [n for n in range(end.frames) if n not in utterance.frames]
        if missing:
            await self._send({"type": "missing", "frames": missing})
            return
        self._utterance = None
        audio = wav(b"".join(utterance.frames[n] for n in range(end.frames)))
        utterance.frames.clear()
        state = self._socket.app.state
        runtime: LlmRuntime = state.runtime
        try:
            heard = await listen(
                state.sessions, runtime.registry, state.transcribe, self._principal.user_id,
                audio, "audio/wav",
            )  # fmt: skip
        except BudgetExceededError:
            return await self._refuse(429, "today's limit is reached")
        except ValueError:
            return await self._refuse(415, "the utterance could not be read")
        except NoListenerError:
            return await self._refuse(503, "voice is not set up")
        except NotHeardError:
            return await self._refuse(503, "could not listen just now")
        finally:
            del audio  # the audio goes no further than this utterance
        if not heard.text:
            await self._send({"type": "unheard", "id": str(utterance.id)})
            return
        await self._send(
            {"type": "words", "id": str(utterance.id), "text": heard.text,
             "language": heard.language}
        )  # fmt: skip
        if end.turn:
            self._answer(utterance.id, heard.text)

    def _answer(self, id: UUID, text: str) -> None:
        """A chat turn on `text`, its reply sent as it is written. A new one stops sending the
        last, which keeps running and storing its reply (the person spoke over it)."""
        if self._reply is not None:
            self._reply.cancel()
        state = self._socket.app.state
        turns: Turns = state.turns
        said, turn = turns.start(
            lambda say: run_turn(
                self._principal, state.sessions, state.keyring, state.runtime, text,
                self._timezone, client_id=id, say=say, spoken=True,
            )
        )  # fmt: skip

        async def relay() -> None:
            try:
                while (piece := await said.get()) is not Ended:
                    await self._send({"type": "restart"} if piece is None else
                                     {"type": "text", "add": piece})  # fmt: skip
                if turn.cancelled() or turn.exception() is not None:
                    await self._send({"type": "failed"})
                else:
                    out = turn.result().model_dump(mode="json")
                    await self._send({"type": "done", "turn": out})
            except WebSocketDisconnect, RuntimeError:
                pass  # the device left; it reads the stored reply under the same id

        self._reply = asyncio.create_task(relay())


@router.websocket("/v1/voice/live")
async def live(socket: WebSocket) -> None:
    found = await socket_principal(socket)
    await socket.accept()  # accepted first, so the close code reaches the device
    if isinstance(found, int):
        await socket.close(code=found)
        return
    try:
        hello = Hello.model_validate_json(await socket.receive_text())
        ZoneInfo(hello.timezone)
    except ValidationError, ZoneInfoNotFoundError, ValueError, KeyError:
        await socket.close(code=POLICY)
        return
    except WebSocketDisconnect:
        return
    await socket.send_json({"type": "ready"})
    await Talk(socket, found, hello.timezone).run()
