"""Talk (ADR 0038, A-98, A-99; docs/architecture/talk.md): the spoken conversation through the
Live front (`pa_sakha_core.front`).

The device streams its microphone the whole time Talk is open; Gemini Live hears it, decides
when the person has finished and answers in its own voice from a card of what Sakha knows.
What acts, remembers or looks deeper goes to the brain through the front's one tool: the chat
turn runs on what the person said (`run_turn`, spoken), with every rule it keeps, and its reply
goes back for the front to say word for word. The front's own exchanges are kept as turns of
the conversation, and the person's words are read into memory as any chat message.

The front's voice reaches the device as one streamed WAV a turn, opened by its player at
`GET /v1/voice/talk/audio/{token}` (as `speech/stream`): a phone's player opens an address, and
plays as the audio comes. Audio and transcripts live in memory for the turn; nothing of either
is written, logged or traced (ADR 0035). The pipes are this process's, so a second instance
behind the balancer needs the socket and the audio on the same task (docs/architecture/talk.md).
"""

import asyncio
import base64
import logging
import math
import random
import re
import secrets
import time
from array import array
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid7
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from opentelemetry import trace
from pydantic import BaseModel, ValidationError

from pa_sakha_api import workflows
from pa_sakha_api.deps import (
    AdultPrincipalDep,
    Principal,
    socket_principal,
    socket_still_allowed,
)
from pa_sakha_api.routes.chat import TurnOut, run_turn
from pa_sakha_api.turns import TooManyTurnsError, Turns
from pa_sakha_core import tasks
from pa_sakha_core.chat import (
    SAID_BY_TALK,
    in_their_way,
    keep_exchange,
    keep_said,
    keep_spoken,
    language_of,
    message_of,
    reply_to,
    said_share,
)
from pa_sakha_core.db.session import user_session
from pa_sakha_core.front import (
    CLAIMS,
    SEARCH,
    TOOL,
    brain_answer,
    card,
    devanagari_as,
    instruction,
    landed,
    turn_status,
)
from pa_sakha_core.llm.registry import Front
from pa_sakha_core.llm.runtime import MeteredCall, budget_state, record_calls, spent_today
from pa_sakha_core.safety import is_crisis
from pa_sakha_core.search import LookUp, SearchError, withheld
from pa_sakha_core.speaking import streamed_wav_head

router = APIRouter(tags=["voice"])
log = logging.getLogger(__name__)

POLICY = 1008
NO_FRONT = 4503  # no front has a key: the device talks through the Live pill instead
CAPPED = 4402  # today's budget is spent
TOO_MANY = 4429
MOST_TALKS = 2  # Talk sessions one person may hold open in this process
MOST_FRAME = 64 * 1024  # bytes of PCM in one frame: 2 s of 16 kHz 16-bit mono
# Less sound than this in a turn whose words were transcribed is a turn the front left silent
# (report 48 section 2.4, an open fault of 3.8): 0.2 s of 24 kHz 16-bit mono.
SILENT_BYTES = 9_600
BYTES_PER_MS = 48  # of the front's voice: 24 kHz, 16-bit, mono
# How loud a piece of the voice is reaches the device this often (in the voice's own time),
# so its wave follows the voice as it plays, however long the player buffered first.
LEVEL_EVERY_MS = 80
LOUD_RMS = 6000.0  # a sample RMS at or above this is full height
OPEN_WITHIN_S = 30.0  # a turn's audio is kept this long after it was made
MOST_TURN_BYTES = 8 * 1024 * 1024  # about three minutes of the front's voice in one turn
SAID_WITHIN_S = 4.0  # an answer the front has not begun to say by then is read by the device
# How long the front waits for the brain's answer: past it the turn goes on behind the talk,
# the front is told so in code's own words and goes on talking, and the result lands when it
# comes, as a message from sakha the front says word for word or the device reads (report 52,
# option A). A turn is about 4 s before the model on a warm cache, longer with tools.
BRAIN_WITHIN_S = 6.0
REOPEN_S = 1.0  # the wait before a session Google ended is opened again
# How often an open Talk checks the person may still talk (`deps.socket_still_allowed`).
STILL_ALLOWED_EVERY_S = 30.0
READ_EVERY = 12  # utterances gathered before they are read into memory
READ_AFTER_S = 600.0  # or this long after the first of them
KEY_REST_S = 3600.0  # a key Google refused a session rests this long
# What Google says when a key's project may not open a session at all, as against the model
# being busy or down (3.8 Flash answered 503 "high demand" on every key on 2026-11-05, report
# 50): only these rest a key the hour, or one outage would rest every key and keep Talk off
# for an hour after the model is back.
KEY_REFUSALS = ("prepayment credits", "free tier is not available", "api key not valid",
                "api_key_invalid", "permission_denied")  # fmt: skip
OPEN_MISSES = 3  # sessions in a row that would not open for the model's reasons: the Live pill
BUSY_REST_S = 30.0  # and a key that met one is not asked again at once
# The closers of task rows whose session ended mid-turn: the loop keeps a weak reference only.
_CLOSING: set[asyncio.Task[None]] = set()
SORRY = SAID_BY_TALK["sorry"]  # said in the person's language (`chat.in_their_way`)
BUSY = SAID_BY_TALK["busy"]
WORKING = SAID_BY_TALK["working"]
# What the front says of a reply that holds a connected provider's data, which a voice that
# trains may not say (report 47): the reply is on the screen, read by the device's own voice.
ON_SCREEN = "It is on your screen."
NOT_FOUND = "The search did not answer just now."
# A query the searcher may not get (`search.withheld`); the front says so in its own words.
NOT_SENT = (
    "Not searched: a search never carries the person's figures or private life. Say so, and "
    "offer to look it up without them."
)
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")


class Hello(BaseModel):
    type: Literal["hello"]
    timezone: str


@dataclass
class Pipe:
    """One turn's voice, from the front to the player that opens its address. It is kept for
    the turn and `OPEN_WITHIN_S` after, and each opening reads it from the start: Android's
    player opened a turn's address again partway through, and a voice read only once answered
    that with a 404 (the founder's test, 2026-11-04)."""

    user_id: UUID
    token: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    made: float = field(default_factory=time.monotonic)
    chunks: list[bytes] = field(default_factory=list[bytes])
    size: int = 0
    closed: bool = False
    more: asyncio.Event = field(default_factory=asyncio.Event)

    def put(self, pcm: bytes) -> None:
        if self.closed or self.size + len(pcm) > MOST_TURN_BYTES:
            return
        self.chunks.append(pcm)
        self.size += len(pcm)
        self._wake()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self._wake()

    def _wake(self) -> None:
        more, self.more = self.more, asyncio.Event()
        more.set()

    async def read(self) -> AsyncIterator[bytes]:
        at = 0
        while True:
            more = self.more
            while at < len(self.chunks):
                yield self.chunks[at]
                at += 1
            if self.closed:
                return
            await more.wait()


@dataclass
class Turn:
    """What one turn of the front holds while it runs."""

    heard: list[str] = field(default_factory=list[str])
    spoken: list[str] = field(default_factory=list[str])
    audio: int = 0
    pipe: Pipe | None = None
    asking: asyncio.Task[None] | None = None  # the brain answering the front's tool call
    answered: bool = False  # the brain's answer went back to the front
    # The result of a turn that ran on past `BRAIN_WITHIN_S`, handed to the front to say.
    landed: bool = False
    status: str | None = None  # what the brain's answer this turn was (`front.Status`)
    reply: str | None = None  # the brain's reply, as stored
    provider_data: bool = False
    searched: bool = False  # the front called `search` this turn
    found: bool = False  # and what it found is in the reply: someone else's words
    crisis: bool = False
    stopped: bool = False  # the person tapped to stop it: what is left is not played
    level_at: int = -LEVEL_EVERY_MS  # the voice's time of the last level sent, in ms

    def words(self) -> str:
        return "".join(self.heard).strip()

    @property
    def brains(self) -> bool:
        """Whether what the front says this turn is the brain's: its tool answer, or a result
        that landed."""
        return self.asking is not None or self.landed


class Talk:
    """One device's spoken conversation: a Live session (opened again when Google ends one)
    between the device's socket and the brain."""

    def __init__(
        self,
        socket: WebSocket,
        principal: Principal,
        timezone: str,
        name: str,
        front: Front,
        keys: list[str],
    ) -> None:
        self._socket, self._principal, self._timezone = socket, principal, timezone
        self._name, self._front, self._keys = name, front, keys
        self._sending = asyncio.Lock()
        self._turn = Turn()
        # The device was told to read a reply the front had left unsaid for SAID_WITHIN_S: a
        # front that begins to say it after that is dropped until the person speaks again,
        # or the phone cut the device's voice and heard the reply twice (report 55, 5.1).
        self._late_read = False
        # Results of turns that ran on past `BRAIN_WITHIN_S`, waiting for a quiet moment to be
        # handed to the front (`_flush`), and the tasks waiting for those turns to end.
        self._landed: list[TurnOut] = []
        self._working: set[asyncio.Task[None]] = set()
        self._live: Any = None
        self._tokens_in = self._tokens_out = 0
        self._calls: list[MeteredCall] = []  # searches since the last meter
        # How many of the person's words to the front wait to be read into memory, and since
        # when; the words themselves wait in the database (`keep_spoken`).
        self._unread = 0
        self._unread_since = 0.0
        # A search found something this Talk: its words are in the Live session's context.
        self._others = False
        self._gone = asyncio.Event()
        self.capped = False
        self.barge_ins = 0  # times the person spoke over Sakha (a signal, replan step 3.1)
        self.code = 1000  # what the socket is closed with when Talk ends
        # Google's handle to take the session up again after it ends it, and its key.
        self._handle: str | None = None
        self._handle_key: str | None = None
        self._key_in_use: str | None = None
        self._misses = 0  # sessions in a row that did not open, not for the key's reasons

    @property
    def _state(self) -> Any:
        return self._socket.app.state

    async def _send(self, message: dict[str, Any]) -> None:
        with suppress(WebSocketDisconnect, RuntimeError):
            async with self._sending:
                await self._socket.send_json(message)

    async def say(self, text: str, *, cloud: bool) -> None:
        """Words the device says itself, outside any turn of the front (`tell_talks`)."""
        await self._send({"type": "read", "text": text, "cloud": cloud})

    async def _shut_out(self) -> bool:
        """Whether the person may no longer talk here (`socket_still_allowed`); when so, Talk
        ends with the code that says why."""
        try:
            code = await socket_still_allowed(self._state, self._principal)
        except Exception:
            log.warning("talk could not check the sign-in", exc_info=True)
            return False
        if code is None:
            return False
        self.code = code
        self._gone.set()
        live = self._live
        if live is not None:
            with suppress(Exception):
                await live.close()
        return True

    async def _watch(self) -> None:
        """The sign-in checked again while the person talks to the front alone."""
        while not self._gone.is_set():
            await asyncio.sleep(STILL_ALLOWED_EVERY_S)
            if await self._shut_out():
                return

    async def run(self) -> None:
        await self._read()  # what a Talk that ended without reading it left, a restart's
        reading = asyncio.create_task(self._device())
        watching = asyncio.create_task(self._watch())
        try:
            while not self._gone.is_set() and not self.capped:
                # A session Google ended is taken up again on its own key while that works.
                resuming = self._handle is not None
                key = self._handle_key if resuming else self._key()
                if key is None:
                    self.code = NO_FRONT  # every key refused: the device uses the Live pill
                    break
                async with user_session(self._state.sessions, self._principal.user_id) as db:
                    now = datetime.now(UTC)
                    system = instruction(
                        await card(db, self._state.keyring, self._principal.user_id,
                                   self._timezone, now)
                    )  # fmt: skip
                opener = self._state.open_front
                opened = False
                try:
                    async with opener(
                        key, self._front.model, self._front.voice, system, handle=self._handle
                    ) as live:
                        opened = True
                        self._misses = 0
                        self._key_in_use = key
                        self._live = live
                        await self._send({"type": "ready"})
                        await self._flush()  # a result that landed while no session was open
                        await self._front_loop(live)
                except Exception as exc:  # a session Google ended or refused: open another
                    # The status code only, never the message: it tells a refused key (403)
                    # from a busy model (429) or a dropped socket (1011) with no content.
                    # The person leaving closes Google's session too (1000, a normal close):
                    # that is no failure, and a warning on every exit hid the ones that are.
                    gone = self._gone.is_set()
                    (log.info if gone else log.warning)(
                        "the live front ended: %s %s",
                        type(exc).__name__,
                        getattr(exc, "code", None) or "",
                    )
                    if gone:
                        break
                    if not opened and resuming:
                        self._handle = None  # it could not be taken up: a fresh one, at once
                        continue
                    if not opened:
                        # A key whose project Google refuses (no free tier, no credit; 3 of
                        # 42 on 2026-11-04) rests, and the next is tried at once; a model that
                        # is busy or down hands Talk to the Live pill after a few tries.
                        resting: dict[str, float] = self._state.front_rests
                        if any(r in str(exc).lower() for r in KEY_REFUSALS):
                            resting[key] = time.monotonic() + KEY_REST_S
                            continue
                        resting[key] = time.monotonic() + BUSY_REST_S
                        self._misses += 1
                        if self._misses >= OPEN_MISSES:
                            self.code = NO_FRONT
                            break
                        continue
                    await self._send({"type": "reconnecting"})
                    await asyncio.sleep(REOPEN_S)
                finally:
                    self._live = None
                    self._end_turn()
        finally:
            reading.cancel()
            watching.cancel()
            with suppress(asyncio.CancelledError):
                await reading
            with suppress(asyncio.CancelledError):
                await watching
            # The turns themselves run on and store their replies, which the chat shows.
            for waiting in self._working:
                waiting.cancel()
            await self._read()
            await self._meter()

    def _key(self) -> str | None:
        """A key not resting, at random, so sessions spread over them."""
        resting: dict[str, float] = self._state.front_rests
        now = time.monotonic()
        free = [k for k in self._keys if resting.get(k, 0.0) <= now]
        return random.choice(free) if free else None

    async def _device(self) -> None:
        """The device's microphone and taps, forwarded to the front."""
        try:
            while True:
                message = await self._socket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if (data := message.get("bytes")) is not None:
                    live = self._live
                    if live is not None and 0 < len(data) <= MOST_FRAME:
                        with suppress(Exception):  # a session closing: the next one hears
                            await live.send_realtime_input(
                                audio={"data": data, "mime_type": "audio/pcm;rate=16000"}
                            )
                elif (text := message.get("text")) is not None:
                    if '"stop"' in text:  # a tap while Sakha speaks: the rest is not played
                        # Only a turn whose voice is being sent can be stopped: a tap that
                        # reaches us after that turn ended (the phone still showed it
                        # speaking) would otherwise silence the next reply, kept but never
                        # played or read (the founder's first Talk on the beta, 2026-11-07).
                        pipe = self._turn.pipe
                        if pipe is not None and not pipe.closed:
                            self._turn.stopped = True
                            pipe.close()
                    elif '"ping"' in text:
                        await self._send({"type": "pong"})
        except WebSocketDisconnect:
            pass
        finally:
            self._gone.set()
            live = self._live
            if live is not None:
                with suppress(Exception):
                    await live.close()

    async def _front_loop(self, live: Any) -> None:
        # The SDK's `receive` ends at each turn's end; one that yields nothing is the session's.
        while not self._gone.is_set():
            got = False
            async for message in live.receive():
                got = True
                if self._gone.is_set():
                    return
                if (usage := getattr(message, "usage_metadata", None)) is not None:
                    self._tokens_in += usage.prompt_token_count or 0
                    self._tokens_out += usage.response_token_count or 0
                if (call := getattr(message, "tool_call", None)) is not None:
                    calls: list[Any] = call.function_calls or []
                    for fc in calls:
                        if self._turn.brains:
                            continue  # one call a turn: the first is being answered
                        if fc.name == TOOL:
                            self._ask(live, fc)
                        elif fc.name == SEARCH:
                            self._look(live, fc)
                if (content := getattr(message, "server_content", None)) is not None:
                    await self._content(content)
                    if self.capped:
                        return
                update = getattr(message, "session_resumption_update", None)
                if update is not None and update.resumable and update.new_handle:
                    self._handle, self._handle_key = update.new_handle, self._key_in_use
                if getattr(message, "go_away", None) is not None:
                    return  # Google ends this session soon: the next opens at once
            if not got:
                return

    def _ask(self, live: Any, fc: Any) -> None:
        turn = self._turn
        # The transcript is the person's own words; the tool's argument is the front's copy,
        # which after a search may be steered by what the search found: a turn on it then
        # runs tainted, so whatever it would change waits for the person (ADR 0010).
        args: dict[str, Any] = fc.args or {}
        own = turn.words()
        said = own or str(args.get("said", "")).strip()
        tainted = not own and self._others
        turn.asking = asyncio.create_task(self._brain(live, turn, fc, said, tainted))

    async def _brain(
        self, live: Any, turn: Turn, fc: Any, said: str, tainted: bool = False
    ) -> None:
        """The chat turn on what the person said, its reply handed back for the front to say;
        past `BRAIN_WITHIN_S`, word that Sakha is on it, and the result lands later (`_land`).
        What the front is handed when the brain has not answered is written in code, in the
        person's language, with a status that says what it is (`front.brain_answer`)."""

        if await self._shut_out():
            return
        await self._send({"type": "thinking", "heard": said})
        begun = time.monotonic()
        client_id = uuid7()
        try:
            task = self._start_turn(said, tainted, client_id)
        except TooManyTurnsError:
            # Past the process's limit on turns at once: queued as a task and run when its
            # place comes (report 52 section 4), or held when nothing can queue it.
            status = "working" if await self._queue_turn(said, tainted) else "held"
            turn.reply = in_their_way(WORKING if status == "working" else BUSY, said)
            await self._answer(live, turn, fc, brain_answer(turn.reply, status))
            return
        try:
            # A crisis turn is waited for whole: the device reads the brain's answer.
            within = None if turn.crisis else BRAIN_WITHIN_S
            out = await asyncio.wait_for(asyncio.shield(task), within)
        except TimeoutError:
            turn.reply = in_their_way(WORKING, said)
            waiting = asyncio.create_task(self._land(task, said, client_id, tainted, begun))
            self._working.add(waiting)
            waiting.add_done_callback(self._working.discard)
            await self._send({"type": "working", "heard": said})
            await self._answer(live, turn, fc, brain_answer(turn.reply, "working"))
            return
        except Exception:
            log.exception("a talk turn could not be answered")
            turn.reply = in_their_way(SORRY, said)
            await self._answer(live, turn, fc, brain_answer(turn.reply, "failed"))
            return
        _timed(begun)
        turn.reply, turn.provider_data = out.reply, out.provider_data
        say = ON_SCREEN if out.provider_data else out.reply
        await self._send({"type": "turn", "said": said, "turn": out.model_dump(mode="json")})
        if out.provider_data:
            await self._send({"type": "read", "text": out.reply, "cloud": False})
        if turn.crisis:
            return  # the front is not asked to say it: the device reads it (`_crisis`)
        if self._live is not live and not out.provider_data:
            # Google ended the session while the brain worked: the call it asked is gone, so
            # the answer is handed to the session open now, as a result that landed.
            self._landed.append(out)
            await self._flush()
            return
        status = turn_status(held=out.held, needs_yes=bool(out.approvals))
        await self._answer(live, turn, fc, brain_answer(say, status))

    async def _queue_turn(self, said: str, tainted: bool) -> bool:
        """The person's words stored and a task queued to answer them: True when it was; False
        when nothing can queue it (no workflows, five waiting already), so the front says
        Sakha is busy instead."""
        if not workflows.running():
            return False
        state, user_id = self._state, self._principal.user_id
        task_id: UUID | None = None
        try:
            message_id = await keep_said(
                state.sessions, state.keyring, user_id, said, tainted=tainted
            )
            async with user_session(state.sessions, user_id) as db:
                task_id = await tasks.open_task(
                    db, state.keyring, user_id, kind="turn", source="talk", title=said,
                    tainted=tainted, turn_id=message_id,
                )  # fmt: skip
            workflow_id = await workflows.enqueue_task(user_id, task_id, message_id, self._timezone)
            async with user_session(state.sessions, user_id) as db:
                await tasks.mark(db, user_id, task_id, "queued", workflow_id=workflow_id)
            try:  # its words are read into memory after a quiet while, as any said in Talk
                await workflows.enqueue_talk_stretch(user_id, message_id, self._timezone)
            except Exception as exc:  # the next Talk, or a later message's wait, reads it
                log.error("a talk stretch's wait was not queued: %s", type(exc).__name__)
        except tasks.TooManyTasksError:
            return False
        except Exception:
            # The message is stored: the sweep answers it as any unanswered one (ADR 0030).
            # A row opened for a task that never queued holds no place in the queue.
            log.exception("a talk turn could not be queued")
            if task_id is not None:
                with suppress(Exception):
                    async with user_session(state.sessions, user_id) as db:
                        await tasks.finish(db, state.keyring, user_id, task_id, "failed")
            return False
        await self._send({"type": "working", "heard": said, "queued": True})
        return True

    async def _listed(self, said: str, client_id: UUID, tainted: bool) -> UUID | None:
        """A turn run on past the cap, listed as a running task while it goes on."""
        state, user_id = self._state, self._principal.user_id
        try:
            async with user_session(state.sessions, user_id) as db:
                message_id = await message_of(db, user_id, client_id)
                return await tasks.open_task(
                    db, state.keyring, user_id, kind="turn", source="talk", title=said,
                    tainted=tainted, turn_id=message_id, status="running",
                )  # fmt: skip
        except Exception:
            log.exception("a talk turn past the cap could not be listed")
            return None

    async def _land(
        self,
        task: asyncio.Task[TurnOut],
        said: str,
        client_id: UUID,
        tainted: bool,
        begun: float,
    ) -> None:
        """A turn that ran on past the cap: its result is shown as it lands and handed to the
        front at the next quiet moment (`_flush`). One that failed is said sorry for by the
        device; its message waits for the sweep's answer as any unanswered one (ADR 0030)."""
        listed = await self._listed(said, client_id, tainted)
        try:
            out = await asyncio.shield(task)
            _timed(begun)
        except asyncio.CancelledError:
            # The session closed; the turn runs on, and its row is closed when it ends.
            if listed is not None:
                closing = asyncio.create_task(self._close_when_done(task, listed, client_id))
                _CLOSING.add(closing)
                closing.add_done_callback(_CLOSING.discard)
            raise
        except Exception:
            log.exception("a talk turn past the cap could not be answered")
            await self._close(listed, client_id, None)
            await self.say(in_their_way(SORRY, said), cloud=True)
            return
        await self._close(listed, client_id, out)
        await self.land(out, said)

    async def _close_when_done(
        self, task: asyncio.Task[TurnOut], listed: UUID, client_id: UUID
    ) -> None:
        try:
            out = await task
        except Exception:
            out = None
        await self._close(listed, client_id, out)

    async def _close(self, listed: UUID | None, client_id: UUID, out: TurnOut | None) -> None:
        """The listed row of a turn run past the cap, finished with how it ended."""
        if listed is None:
            return
        state, user_id = self._state, self._principal.user_id
        with suppress(Exception):
            async with user_session(state.sessions, user_id) as db:
                if out is None:
                    await tasks.finish(db, state.keyring, user_id, listed, "failed")
                    return
                message_id = await message_of(db, user_id, client_id)
                reply = await reply_to(db, user_id, message_id) if message_id else None
                status = "needs_approval" if out.approvals else "done"
                await tasks.finish(
                    db, state.keyring, user_id, listed, status, reply_id=reply, say=out.reply
                )

    async def land(self, out: TurnOut, said: str) -> None:
        """A result that comes after the front was told Sakha is on it: shown as a late turn,
        then handed to the front at the next quiet moment, or read by the device when it holds
        a provider's data (report 47)."""
        await self._send(
            {"type": "turn", "said": said, "turn": out.model_dump(mode="json"), "late": True}
        )
        if out.provider_data:  # never said by the front, which trains (report 47)
            await self.say(out.reply, cloud=False)
            return
        self._landed.append(out)
        await self._flush()

    async def _flush(self) -> None:
        """A landed result is handed to the front when no turn is under way, as a message from
        sakha it says word for word (`front.landed`); left unsaid, the device reads it."""
        from google.genai import types

        live, turn = self._live, self._turn
        if not self._landed or live is None or self._gone.is_set():
            return
        if turn.brains or turn.heard or turn.audio or turn.spoken:
            return  # after this turn: `_finish` comes back here
        out = self._landed.pop(0)
        needs_yes = bool(out.approvals)
        turn.landed, turn.answered, turn.reply = True, True, out.reply
        turn.status = "needs_yes" if needs_yes else "done"
        try:
            await live.send_client_content(
                turns=types.Content(
                    role="user", parts=[types.Part(text=landed(out.reply, needs_yes=needs_yes))]
                ),
                turn_complete=True,
            )
        except Exception:
            await self._finish(turn)  # the session is going: the device reads it
            return
        # Watched beside the loop that calls this: waiting here held up the front's messages
        # for `SAID_WITHIN_S`, so its own voice for the result went unread and was dropped.
        watching = asyncio.create_task(self._read_if_unsaid(turn))
        self._working.add(watching)
        watching.add_done_callback(self._working.discard)

    async def _level(self, turn: Turn, pcm: bytes) -> None:
        """How loud this piece of the voice is, timed from the turn's first sound."""
        at = (turn.audio - len(pcm)) // BYTES_PER_MS
        if at - turn.level_at < LEVEL_EVERY_MS:
            return
        turn.level_at = at
        await self._send({"type": "level", "v": round(loudness(pcm), 2), "at": at})

    async def _answer(self, live: Any, turn: Turn, fc: Any, response: dict[str, Any]) -> None:
        """A tool's answer to the front, and the device's voices for it when the front leaves
        it unsaid."""
        from google.genai import types

        with suppress(Exception):
            await live.send_tool_response(
                function_responses=[
                    types.FunctionResponse(id=fc.id, name=fc.name, response=response)
                ]
            )
        turn.answered = True
        turn.status = str(response.get("status"))
        await self._read_if_unsaid(turn)

    async def _read_if_unsaid(self, turn: Turn) -> None:
        await asyncio.sleep(SAID_WITHIN_S)
        if turn is self._turn and turn.audio == 0:
            await self._finish(turn)  # the front left the answer unsaid: the device says it

    def _look(self, live: Any, fc: Any) -> None:
        turn = self._turn
        args: dict[str, Any] = fc.args or {}
        query = str(args.get("query", "")).strip() or turn.words()
        turn.searched = True
        turn.asking = asyncio.create_task(self._search(live, turn, fc, query))

    async def _search(self, live: Any, turn: Turn, fc: Any, query: str) -> None:
        """A Google search for the front (A-100); what it found is someone else's words, so the
        exchange is kept tainted."""
        if withheld(query) is not None:
            turn.reply = NOT_SENT
            await self._answer(live, turn, fc, {"status": "error", "found": NOT_SENT})
            return
        await self._send({"type": "searching", "query": query})
        heard = f"{turn.words()} {query}"
        language = "Nepali, in Devanagari" if _DEVANAGARI.search(heard) else "English"
        try:
            look_up: LookUp = self._state.look_up
            # The person's day, which the search is told is today: UTC's is the day before
            # until 05:45 in Kathmandu.
            now = datetime.now(ZoneInfo(self._timezone))
            found = await look_up(self._state.searchers, query, language, now)
        except SearchError:
            turn.reply = NOT_FOUND
            response: dict[str, Any] = {"status": "error", "found": NOT_FOUND}
        else:
            self._calls.append(found.call)
            turn.found = self._others = True
            turn.reply = found.text
            response = {"status": "ok", "found": found.text, "sources": found.sources}
        await self._answer(live, turn, fc, response)

    def _start_turn(
        self, said: str, tainted: bool = False, client_id: UUID | None = None
    ) -> asyncio.Task[TurnOut]:
        state = self._state
        turns: Turns = state.turns
        _, task = turns.start(
            self._principal.user_id,
            lambda say: run_turn(
                self._principal, state.sessions, state.keyring, state.runtime, said,
                self._timezone, tainted=tainted, client_id=client_id or uuid7(), say=say,
                spoken=True,
            ),
            urgent=is_crisis(said),
        )  # fmt: skip
        return task

    async def _turn_on(self, said: str, tainted: bool = False) -> TurnOut:
        return await self._start_turn(said, tainted)

    async def _content(self, content: Any) -> None:
        turn = self._turn
        if (heard := getattr(content, "input_transcription", None)) and heard.text:
            turn.heard.append(heard.text)
            self._late_read = False  # the person speaks: a real turn
            words = turn.words()
            await self._send({"type": "hearing", "text": words})
            if not turn.crisis and is_crisis(words):
                # Crisis care is the brain's, by rule (ADR 0011): the front's own answer is not
                # played, and the brain's is read by the device once the turn ends.
                turn.crisis = True
                if turn.pipe is not None:
                    turn.pipe.close()
        if model := getattr(content, "model_turn", None):
            parts: list[Any] = model.parts or []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline is None or not inline.data:
                    continue
                data = inline.data
                pcm = data if isinstance(data, bytes) else base64.b64decode(data)
                turn.audio += len(pcm)
                if turn.crisis or turn.stopped or (self._late_read and not turn.heard):
                    continue
                if turn.pipe is None:
                    turn.pipe = self._pipe()
                    await self._send(
                        {"type": "audio", "url": f"/v1/voice/talk/audio/{turn.pipe.token}"}
                    )
                turn.pipe.put(pcm)
                await self._level(turn, pcm)
        if (out := getattr(content, "output_transcription", None)) and out.text:
            if not (self._late_read and not turn.heard):
                turn.spoken.append(out.text)
        if getattr(content, "interrupted", False):
            # The person spoke over Sakha: what is left is not played, and the turn ends here
            # (what was said of it is kept), so their new words start the next.
            turn.stopped = True
            self.barge_ins += 1
            if turn.pipe is not None:
                turn.pipe.close()
            await self._send({"type": "interrupted"})
            if turn.asking is None or turn.answered:
                await self._finish(turn)
                return
        if getattr(content, "turn_complete", False):
            await self._turn_complete()

    def _pipe(self) -> Pipe:
        pipes: dict[str, Pipe] = self._state.talk_audio
        now = time.monotonic()
        old = [t for t, p in pipes.items() if now - p.made > (OPEN_WITHIN_S if p.closed else 300)]
        for token in old:
            pipes.pop(token).close()
        pipe = Pipe(self._principal.user_id)
        pipes[pipe.token] = pipe
        return pipe

    async def _turn_complete(self) -> None:
        turn = self._turn
        if self._late_read and not turn.heard and turn.asking is None:
            # The late front finished saying what the device already read: no second `done`.
            self._late_read = False
            self._end_turn()
            await self._meter()
            return
        if turn.brains and not turn.crisis:
            if not turn.answered:
                # 3.8 ends the turn that called the tool before the answer (report 48 section
                # 2.4): the turn goes on until the answer is back with the front and said.
                return
            if turn.audio == 0 and not turn.spoken and not turn.stopped:
                return  # that early end, come after the answer: the answer is said next
        await self._finish(turn)

    async def _finish(self, turn: Turn) -> None:
        if turn is not self._turn:
            return  # finished already
        self._end_turn()
        said = turn.words()
        spoken = "".join(turn.spoken).strip()
        if turn.crisis:
            await self._crisis(turn, said)
        else:
            if (not turn.brains or turn.searched) and said and spoken:
                if written := devanagari_as(spoken):
                    # How often the front writes Hindi for Nepali (report 49 section 5.7).
                    log.info("talk: the front answered in %s", written)
                await self._keep(said, spoken, tainted=turn.found)
            if turn.brains and not turn.searched and turn.reply and spoken:
                # How much of the brain's reply the front said as written (report 49 section
                # 5.1): a share of its words in order, logged with no word of either. Said in
                # the other script, it was put into the other language, which a share of
                # words would count as drift. (Romanised Nepali and English are not told
                # apart here: `language_of` reads too little of a short reply to be sure.)
                scripts = {language_of(text) == "Devanagari" for text in (turn.reply, spoken)}
                if len(scripts) > 1:
                    log.info("talk: the front said the reply in another script")
                else:
                    share = said_share(turn.reply, spoken)
                    log.info("talk: the front said %.2f of the reply", share)
            if not turn.searched and turn.status != "done" and spoken and CLAIMS.search(spoken):
                # The front said Sakha was updating, saving or working on something in a turn
                # the brain had not said was done (report 52 section 5): a count with no word
                # of it, beside the share above, so a week of the beta gives the claim rate.
                log.info("talk: the front claimed work it was not told was done")
            text = turn.reply if turn.brains else spoken
            if turn.audio < SILENT_BYTES and not turn.stopped and text and not turn.provider_data:
                self._late_read = True
                await self._send({"type": "read", "text": text, "cloud": True})
        await self._send({"type": "done"})
        await self._meter()
        await self._flush()  # a result that landed during this turn

    async def _crisis(self, turn: Turn, said: str) -> None:
        """The brain's own crisis answer, read by the device: the one asked already, or a turn
        on what was heard."""
        if turn.asking is not None:
            with suppress(Exception):
                await turn.asking
            if turn.reply is not None:
                await self._send({"type": "read", "text": turn.reply, "cloud": True})
                return
        if not said:
            return
        try:
            out = await self._turn_on(said)
        except Exception:
            log.exception("a crisis turn could not be answered")
            await self._send({"type": "read", "text": SORRY, "cloud": True})
            return
        await self._send({"type": "turn", "said": said, "turn": out.model_dump(mode="json")})
        await self._send({"type": "read", "text": out.reply, "cloud": True})

    def _end_turn(self) -> None:
        if self._turn.pipe is not None:
            self._turn.pipe.close()
        self._turn = Turn()

    async def _keep(self, said: str, spoken: str, *, tainted: bool = False) -> None:
        state = self._state
        user_id = self._principal.user_id
        try:
            kept = await keep_exchange(
                state.sessions, state.keyring, user_id, said, spoken, self._timezone,
                tainted=tainted, capture=False,
            )  # fmt: skip
        except Exception:
            log.exception("a talk exchange was not kept")
            return
        await self._send(
            {"type": "kept", "said": said, "reply": spoken, "disclosure": kept.disclosure}
        )
        if workflows.running():
            try:  # read after a quiet while if this process stops before the session reads it
                await workflows.enqueue_talk_stretch(user_id, kept.said_id, self._timezone)
            except Exception as exc:  # the next Talk, or a later message's wait, reads it
                log.error("a talk stretch's wait was not queued: %s", type(exc).__name__)
        # The person's words are read into memory a stretch at a time (`keep_spoken`).
        if not self._unread:
            self._unread_since = time.monotonic()
        self._unread += 1
        if self._unread >= READ_EVERY or time.monotonic() - self._unread_since > READ_AFTER_S:
            await self._read()

    async def _read(self) -> None:
        """The person's words waiting to be read, as one capture to be read into memory."""
        self._unread = 0
        state = self._state
        user_id = self._principal.user_id
        try:
            capture = await keep_spoken(state.sessions, state.keyring, user_id, self._timezone)
        except Exception:
            log.exception("a talk session's words were not kept for memory")
            return
        if capture is not None and workflows.running():
            try:
                await workflows.enqueue_extraction(user_id, capture, self._timezone)
            except Exception as exc:  # recorded as owed with the capture: the sweep queues it
                log.error("a talk session's sorting was not queued: %s", type(exc).__name__)

    async def _meter(self) -> None:
        """The front's tokens and searches since the last meter, on the day's spend; a person
        whose budget is spent hears no more of it today."""
        tokens_in, tokens_out = self._tokens_in, self._tokens_out
        calls, self._calls = self._calls, []
        if tokens_in or tokens_out:
            self._tokens_in = self._tokens_out = 0
            cost = self._front.cost(tokens_in, tokens_out).quantize(Decimal("0.00000001"))
            front = MeteredCall(
                tier="front", endpoint=self._name, model=self._front.model,
                input_tokens=tokens_in, cache_read_tokens=0, cache_write_tokens=0,
                output_tokens=tokens_out, cost_usd=cost, fallback=False, zdr=self._front.zdr,
            )  # fmt: skip
            calls.append(front)
        if not calls:
            return
        state = self._state
        user_id = self._principal.user_id
        try:
            async with user_session(state.sessions, user_id) as db:
                await record_calls(db, user_id, calls, state.runtime.registry.version)
                spent = await spent_today(db, user_id)
        except Exception:
            log.exception("a talk session was not metered")
            return
        if budget_state(spent, state.runtime.registry.budgets["free"]) == "hard":
            self.capped = True


def _timed(begun: float) -> None:
    """How long the brain took on a spoken turn, in time or past the cap, as a number with no
    word of the turn: a week of the beta gives the times `BRAIN_WITHIN_S` is set against (the
    front eval's timing trial, 2026-11-08: a 3 s cap brought the first sound from 6.9 s to 4.0
    s on a scripted brain, and the real brain's times were not known)."""
    log.info("talk: the brain answered in %.1f s", time.monotonic() - begun)


def loudness(pcm: bytes) -> float:
    """The RMS of 16-bit samples as a share of `LOUD_RMS`, 0 to 1."""
    samples = array("h", pcm[: len(pcm) - len(pcm) % 2])
    if not samples:
        return 0.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    return min(1.0, rms / LOUD_RMS)


async def tell_talks(state: Any, user_id: UUID, text: str, *, cloud: bool) -> int:
    """A reply made outside the spoken conversation (a card answered on the screen) is said
    by the person's open Talk sessions, which play it as a reply of their own: the founder
    chose a topic on a card and heard nothing (2026-11-07). Returns how many were told."""
    talking: dict[UUID, set[Talk]] = state.talking
    sessions = list(talking.get(user_id, ()))
    for session in sessions:
        await session.say(text, cloud=cloud)
    return len(sessions)


async def land_in_talks(state: Any, user_id: UUID, out: TurnOut, said: str) -> int:
    """A queued task's result (`workflows.run_task`) lands in the person's open Talk sessions
    as a turn past the cap does (`Talk.land`). Returns how many were told."""
    talking: dict[UUID, set[Talk]] = state.talking
    sessions = list(talking.get(user_id, ()))
    for session in sessions:
        await session.land(out, said)
    return len(sessions)


@router.websocket("/v1/voice/talk")
async def talk(socket: WebSocket) -> None:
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
    state = socket.app.state
    chain: list[tuple[str, Front, list[str]]] = state.fronts
    if not chain:
        await socket.close(code=NO_FRONT)
        return
    async with user_session(state.sessions, found.user_id) as db:
        spent = await spent_today(db, found.user_id)
    if budget_state(spent, state.runtime.registry.budgets["free"]) == "hard":
        await socket.close(code=CAPPED)
        return
    talks: Counter[UUID] = state.talks
    if talks[found.user_id] >= MOST_TALKS:
        await socket.close(code=TOO_MANY)
        return
    talks[found.user_id] += 1
    name, front, keys = chain[0]
    session = Talk(socket, found, hello.timezone, name, front, keys)
    talking: dict[UUID, set[Talk]] = state.talking
    talking.setdefault(found.user_id, set()).add(session)
    try:
        await session.run()
    finally:
        talks.subtract((found.user_id,))
        talking[found.user_id].discard(session)
        trace.get_current_span().set_attribute("pa_sakha.barge_in", session.barge_ins)
        with suppress(Exception):
            await socket.close(code=CAPPED if session.capped else session.code)


async def _played(pipe: Pipe) -> AsyncIterator[bytes]:
    yield streamed_wav_head()
    async for pcm in pipe.read():
        yield pcm


@router.get(
    "/v1/voice/talk/audio/{token}",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"audio/wav": {}}, "description": "One turn's voice, as it is said"},
        404: {"description": "No such turn, or it was opened already"},
    },
)
async def talk_audio(
    request: Request, token: str, principal: AdultPrincipalDep
) -> StreamingResponse:
    """One turn of the front's voice as a WAV whose length is not known yet, sent as it is
    said; opened by the person whose turn it is, again from the start if their player asks."""
    pipes: dict[str, Pipe] = request.app.state.talk_audio
    pipe = pipes.get(token)
    if pipe is None or pipe.user_id != principal.user_id:
        raise HTTPException(status_code=404, detail="no such turn")
    return StreamingResponse(
        _played(pipe), media_type="audio/wav", headers={"cache-control": "no-store"}
    )
