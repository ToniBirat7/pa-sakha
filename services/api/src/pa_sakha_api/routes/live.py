"""Live voice (docs/architecture/live-voice.md, report 43 step 2): the device streams the
microphone while the person speaks, so nothing is uploaded after they stop. The words are
heard by the same listeners as a clip, and they take the same turn; only the transport is new.
The audio is held for one utterance and never stored."""

import asyncio
import logging
import struct
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field, replace
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from pa_sakha_api.deps import Principal, Said, socket_principal, socket_still_allowed
from pa_sakha_api.routes.chat import run_turn
from pa_sakha_api.turns import Ended, TooManyTurnsError, Turns
from pa_sakha_core.llm.runtime import BudgetExceededError, LlmRuntime
from pa_sakha_core.safety import is_crisis
from pa_sakha_core.speech import Heard, NoListenerError, NotHeardError, listen

router = APIRouter(tags=["voice"])
log = logging.getLogger(__name__)

RATE = 16_000  # Hz, mono, 16-bit little-endian
HEAD = 4  # bytes of big-endian frame number before each frame's audio
MOST_FRAMES = 10_000  # 100 ms frames are 3,000 for the longest utterance; smaller ones fit too
# A peek this many frames past the last cut (20 s) is a cut: what was said up to that pause is
# heard as one stretch while the person goes on, so a dump of minutes is never one hearing.
STRETCH_FRAMES = 200
MOST_BYTES = 10 * 1024 * 1024  # five minutes of this PCM, held for one utterance
POLICY = 1008  # the close code for a first message that is not `hello`
# Live sockets one person may hold open in this process: a phone, a browser, and one being
# opened again. More are a client gone wrong (hardening backlog B7); the device falls back to
# the clip routes on a refusal.
MOST_SOCKETS = 3
TOO_MANY = 4429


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
    # The frame count of the last peek when nothing was said after it: the device streams the
    # silence that ends an utterance, so its frames grow past the peek's while its words do not,
    # and the peek's hearing stands for the whole (without this every turn was heard twice).
    peeked: int | None = Field(default=None, ge=1, le=MOST_FRAMES)


class Peek(BaseModel):
    """At a pause: hear what was said so far while the rest of the silence is waited out."""

    type: Literal["peek"]
    frames: int = Field(ge=1, le=MOST_FRAMES)


class SayIn(BaseModel):
    type: Literal["say"]
    id: UUID
    text: Said = Field(min_length=1, max_length=8_000)


class Ping(BaseModel):
    """Is the socket still there? Answered with `pong`: a socket gone half open on a change of
    network closes nothing, and the device would wait on it for words that cannot come."""

    type: Literal["ping"]


Incoming = TypeAdapter[Start | Peek | End | SayIn | Ping](
    Annotated[Start | Peek | End | SayIn | Ping, Field(discriminator="type")]
)


def wav(pcm: bytes) -> bytes:
    """The utterance as a WAV file, which every listener takes."""
    fmt = struct.pack("<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16)  # PCM, mono, rate, bytes/s, 16-bit
    head = struct.pack("<4sI4s4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16)
    return head + fmt + struct.pack("<4sI", b"data", len(pcm)) + pcm


type Hearing = asyncio.Task[Heard | None]


def joined(parts: list[Heard]) -> Heard:
    """The stretches of one utterance heard as one: their words in order, the language of the
    longest, and the seconds and calls of all (each stretch was metered as it was heard)."""
    if len(parts) == 1:
        return parts[0]
    said = [p for p in parts if p.text]
    longest = max(said, key=lambda p: len(p.text)) if said else parts[-1]
    return replace(
        longest,
        text=" ".join(p.text for p in said),
        seconds=sum(p.seconds for p in parts),
    )


@dataclass
class Utterance:
    id: UUID
    frames: dict[int, bytes] = field(default_factory=dict[int, bytes])
    size: int = 0
    # Stretches already sent to be heard, each up to a pause (`STRETCH_FRAMES`), and the frame
    # the next one starts at.
    stretches: list[tuple[int, int, Hearing]] = field(
        default_factory=list[tuple[int, int, Hearing]]
    )
    cut: int = 0
    # The words from `cut` to a pause, asked for at that pause; used at the end when nothing
    # was said after them, as the clip routes' early words are (A28).
    peeked: tuple[int, Hearing] | None = None

    def audio(self, start: int, end: int) -> bytes:
        return wav(b"".join(self.frames[n] for n in range(start, end)))

    def drop(self) -> None:
        self.frames.clear()
        for _, _, hearing in self.stretches:
            hearing.cancel()
        self.stretches.clear()
        if self.peeked is not None:
            self.peeked[1].cancel()
            self.peeked = None


class Talk:
    """One socket's conversation: at most one utterance being heard and one reply being sent."""

    def __init__(self, socket: WebSocket, principal: Principal, timezone: str) -> None:
        self._socket, self._principal, self._timezone = socket, principal, timezone
        self._utterance: Utterance | None = None
        self._reply: asyncio.Task[None] | None = None
        # The ended utterance being heard: its own task, so the socket is read meanwhile (a ping
        # is answered, a new utterance can start) and not after a hearing of seconds.
        self._ending: asyncio.Task[None] | None = None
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
            # The turn runs to its end and stores its reply; only the sending stops. An utterance
            # still being heard is heard again on the socket the device opens next.
            if self._reply is not None:
                self._reply.cancel()
            self._stop_ending()
            self._start(None)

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
                self._stop_ending()  # the device has given up on that one's words
                self._start(Utterance(id))
            case Peek(frames=frames):
                self._peek(frames)
            case End():
                self._ending = asyncio.create_task(self._ended(incoming))
            case SayIn(id=id, text=words):
                self._answer(id, words)
            case Ping():
                await self._send({"type": "pong"})

    def _stop_ending(self) -> None:
        if self._ending is not None:
            self._ending.cancel()
            self._ending = None

    async def _ended(self, end: End) -> None:
        try:
            await self._end(end)
        except WebSocketDisconnect, RuntimeError:
            pass  # the device left; it sends the utterance again on the socket it opens next
        except Exception:
            log.exception("a live utterance could not be ended")

    def _start(self, utterance: Utterance | None) -> None:
        if self._utterance is not None:
            self._utterance.drop()
        self._utterance = utterance

    def _peek(self, frames: int) -> None:
        utterance = self._utterance
        if (
            utterance is None
            or frames <= utterance.cut
            or any(n not in utterance.frames for n in range(utterance.cut, frames))
        ):
            return  # the early words are a head start, never a refusal
        if utterance.peeked is not None:
            utterance.peeked[1].cancel()
            utterance.peeked = None
        start, audio = utterance.cut, utterance.audio(utterance.cut, frames)
        if frames - start >= STRETCH_FRAMES:
            # A long stretch ends at this pause: heard now, whatever is said after it.
            utterance.stretches.append((start, frames, asyncio.create_task(self._heard(audio))))
            utterance.cut = frames
            return

        async def early() -> Heard | None:
            heard = await self._heard(audio)
            if heard is not None and heard.text and not utterance.stretches:
                with suppress(WebSocketDisconnect, RuntimeError):
                    await self._send({"type": "early", "id": str(utterance.id), "text": heard.text})
            return heard

        utterance.peeked = (frames, asyncio.create_task(early()))

    async def _heard(self, audio: bytes) -> Heard | None:
        try:
            return await self._hear(audio)
        except Exception:  # at the end this stretch is heard again, and its error given
            return None

    async def _hear(self, audio: bytes) -> Heard:
        state = self._socket.app.state
        runtime: LlmRuntime = state.runtime
        try:
            return await listen(
                state.sessions, runtime.registry, state.transcribe, self._principal.user_id,
                audio, "audio/wav",
            )  # fmt: skip
        finally:
            del audio  # the audio goes no further than this utterance

    async def _frame(self, data: bytes) -> None:
        utterance = self._utterance
        if utterance is None or len(data) <= HEAD:
            return
        number = int.from_bytes(data[:HEAD], "big")
        if number >= MOST_FRAMES or number in utterance.frames:
            return  # a frame sent again after a reconnect is already here
        utterance.size += len(data) - HEAD
        if utterance.size > MOST_BYTES:
            self._start(None)
            await self._refuse(413, "the utterance is over 10 MB")
            return
        utterance.frames[number] = data[HEAD:]

    async def _end(self, end: End) -> None:
        utterance = self._utterance
        if utterance is None:
            await self._refuse(422, "no utterance was started")
            return
        code = await socket_still_allowed(self._socket.app.state, self._principal)
        if code is not None:
            # Signed out, revoked or restricted since the socket opened: nothing is heard.
            self._utterance = None
            utterance.drop()
            with suppress(WebSocketDisconnect, RuntimeError):
                await self._socket.close(code=code)
            return
        missing = [n for n in range(end.frames) if n not in utterance.frames]
        if missing:
            await self._send({"type": "missing", "frames": missing})
            return
        if end.frames < utterance.cut:
            await self._refuse(422, "the utterance ends before a stretch already heard")
            return
        self._utterance = None
        peeked = utterance.peeked
        quiet_after = peeked is not None and end.peeked == peeked[0] <= end.frames
        try:  # whatever ends this (a new utterance, the socket gone), the audio is dropped
            tail = (
                await peeked[1]
                if peeked is not None and (peeked[0] == end.frames or quiet_after)
                else None
            )
            parts: list[Heard] = []
            for start, stop, hearing in utterance.stretches:
                part = await hearing
                parts.append(
                    part if part is not None else await self._hear(utterance.audio(start, stop))
                )
            if end.frames > utterance.cut:
                if tail is None:
                    tail = await self._hear(utterance.audio(utterance.cut, end.frames))
                parts.append(tail)
            heard = joined(parts)
        except BudgetExceededError:
            return await self._refuse(429, "today's limit is reached")
        except ValueError:
            return await self._refuse(415, "the utterance could not be read")
        except NoListenerError:
            return await self._refuse(503, "voice is not set up")
        except NotHeardError:
            return await self._refuse(503, "could not listen just now")
        finally:
            utterance.drop()
        if not heard.text:
            await self._send({"type": "unheard", "id": str(utterance.id)})
            return
        await self._send(
            {"type": "words", "id": str(utterance.id), "text": heard.text,
             "language": heard.language}
        )  # fmt: skip
        if end.turn:
            self._answer(utterance.id, heard.text)

    async def _refused_reply(self, id: UUID) -> None:
        with suppress(WebSocketDisconnect, RuntimeError):
            await self._send(
                {"type": "error", "status": 429, "id": str(id),
                 "detail": "Sakha is still answering your last messages. Try again in a moment."}
            )  # fmt: skip

    def _answer(self, id: UUID, text: str) -> None:
        """A chat turn on `text`, its reply sent as it is written. A new one stops sending the
        last, which keeps running and storing its reply (the person spoke over it)."""
        if self._reply is not None:
            self._reply.cancel()
        state = self._socket.app.state
        turns: Turns = state.turns
        try:
            said, turn = turns.start(
                self._principal.user_id,
                lambda say: run_turn(
                    self._principal, state.sessions, state.keyring, state.runtime, text,
                    self._timezone, client_id=id, say=say, spoken=True,
                ),
                urgent=is_crisis(text),
            )  # fmt: skip
        except TooManyTurnsError:  # nothing started or stored: the device says so
            self._reply = asyncio.create_task(self._refused_reply(id))
            return

        # Each piece names the turn's message id: after a reconnect an older reply can still be
        # sending when a newer one starts, and the device keeps each to its own turn.
        mine = {"id": str(id)}

        async def relay() -> None:
            try:
                while (piece := await said.get()) is not Ended:
                    await self._send({"type": "restart", **mine} if piece is None else
                                     {"type": "text", "add": piece, **mine})  # fmt: skip
                if turn.cancelled() or turn.exception() is not None:
                    await self._send({"type": "failed", **mine})
                else:
                    out = turn.result().model_dump(mode="json")
                    await self._send({"type": "done", "turn": out, **mine})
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
    sockets: Counter[UUID] = socket.app.state.live_sockets
    if sockets[found.user_id] >= MOST_SOCKETS:
        await socket.close(code=TOO_MANY)
        return
    sockets[found.user_id] += 1
    try:
        await socket.send_json({"type": "ready"})
        await Talk(socket, found, hello.timezone).run()
    finally:
        sockets.subtract((found.user_id,))
