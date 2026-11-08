"""What the person said aloud, as text (ADR 0035): one utterance's audio to a listener in the
registry (`may_hear`: one that keeps nothing, or Gemini under A-92). The audio lives in memory
for the request and is never stored or logged by us; the words go on as the person's own,
through the same turn as typed words."""

import asyncio
import base64
import io
import logging
import math
import time
import wave
from collections.abc import Awaitable, Callable, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass, replace
from decimal import Decimal
from uuid import UUID

import httpx2
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core import voice_tries
from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.keys import ATTEMPTS, Attempt
from pa_sakha_core.llm.registry import Listener, Registry
from pa_sakha_core.llm.router import BASE_URLS, api_keys
from pa_sakha_core.llm.runtime import (
    BudgetExceededError,
    MeteredCall,
    budget_state,
    record_attempts,
    record_calls,
    spent_today,
)
from pa_sakha_core.safety import visible
from pa_sakha_core.settings import Settings

log = logging.getLogger(__name__)

MAX_SECONDS = 60
MAX_BYTES = 2 * 1024 * 1024
# The containers a phone or browser records in: Chrome and Android's webm or ogg with Opus,
# Safari and iOS's mp4, and wav for tests and the benchmark.
KINDS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}
# Gemini's names for the three of those not on its list of audio types (report 42 section 2.1).
GEMINI_KINDS = {"audio/mp4": "audio/m4a", "audio/x-m4a": "audio/m4a", "audio/x-wav": "audio/wav"}

# Words in each way of writing, given to Whisper as the text before the clip. Without them a
# romanised Nepali utterance was taken for English and came back reworded ("Call Sita at
# 9.00 AM"), and Devanagari came back misspelt (trial of 2026-10-31). Fixed text, never the
# person's own.
PRIMER = "Bholi bihana Sita didi lai phone garnu chha. भोलि बिहान। Kal subah call karna hai."


GEMINI = "https://generativelanguage.googleapis.com/v1beta"
# Gemini hears the clip as a request with this instruction (A-92). Fixed text, never the
# person's own; the same scripts as the primer.
HEAR = (
    "Transcribe this recording exactly as it was said, and nothing else. Write Nepali said in "
    "Nepali in Devanagari, English words in Latin letters, and Nepali said in Latin letters as it "
    "was said, for example: " + PRIMER + " If nothing was said, answer with nothing."
)
# Where the next request starts in a listener's keys: free keys are limited per project, so
# turns are spread over them rather than spending the first key's quota first.
_turn: dict[str, int] = {}
# A key the provider refuses for itself (401, 402, 403) rests a day, as the chat key pool's do
# (`llm.keys`): on 2026-11-04 two free Gemini keys answered 402 and 403 to every clip and each
# took one of a clip's `GEMINI_TRIES`.
REFUSED_REST_S = 86_400.0
_refused: dict[str, float] = {}
# A key the provider says is over its limit (429) rests a minute, the window the free tier's
# per-minute limits count in; the voice itself goes on with its other keys (report 48 D8).
LIMITED_REST_S = 60.0
# How many requests a minute one key takes for one voice or listener before the next key is
# asked instead: the free TTS voices allow about three a minute a project (report 43, third
# party), and a fourth met a 429 that cost one of a sentence's tries (report 48 D9).
A_MINUTE = 3
MINUTE_S = 60.0
_asked: dict[tuple[str, str], list[float]] = {}


# Each key's place in its provider's list, which `provider_attempts` names in place of the key.
_slots: dict[str, int] = {}


def attempted(endpoint: str, key: str, status: int, started: float) -> None:
    """One request to one key, for `ops health` (no user, no content): kept where the caller
    collects attempts (`ATTEMPTS`), as the chat's are. `started` is a `time.perf_counter()`."""
    attempts = ATTEMPTS.get()
    if attempts is not None:
        attempts.append(
            Attempt(
                endpoint=endpoint,
                slot=_slots.get(key, -1),
                status=status,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        )


def note_slots(keys: list[str]) -> list[str]:
    """`keys`, each remembered by its place in the list."""
    for slot, key in enumerate(keys):
        _slots.setdefault(key, slot)
    return keys


def refused(key: str, status: int) -> None:
    """Rests `key` when `status` says the provider refuses the key itself, or a minute when it
    says the key is over its limit."""
    if status in (401, 402, 403):
        _refused[key] = time.monotonic() + REFUSED_REST_S
    elif status == 429:
        _refused[key] = max(_refused.get(key, 0.0), time.monotonic() + LIMITED_REST_S)


def asked(name: str, key: str) -> None:
    """One request to `key` for `name`, counted against its minute."""
    now = time.monotonic()
    times = [t for t in _asked.get((name, key), []) if now - t < MINUTE_S]
    times.append(now)
    _asked[(name, key)] = times


def _fresh(name: str, key: str, now: float) -> bool:
    return sum(1 for t in _asked.get((name, key), []) if now - t < MINUTE_S) < A_MINUTE


def rotated(name: str, keys: list[str]) -> list[str]:
    """The keys that are not refused nor asked `A_MINUTE` times this minute for `name`, starting
    one further along each time; all of them when none is left."""
    now = time.monotonic()
    usable = [k for k in keys if _refused.get(k, 0.0) <= now and _fresh(name, k, now)] or keys
    start = _turn.get(name, 0) % len(usable)
    _turn[name] = start + 1
    return usable[start:] + usable[:start]


def may_hear(listener: Listener) -> bool:
    """Only a listener that keeps nothing and does not train, or one the founder allowed by a
    recorded decision, takes a person's voice."""
    return (listener.zdr and not listener.trains) or listener.allowed_by is not None


class NotHeardError(RuntimeError):
    """No listener could be reached; the person is told to try again or type."""


class NoListenerError(NotHeardError):
    """No listener the person's voice may go to has a key: the microphone is off."""


@dataclass(frozen=True)
class Heard:
    text: str
    language: str | None
    seconds: float
    call: MeteredCall
    # Another listener's answer that came back as well and was not taken (`HEDGE_S`): metered,
    # since it was spent.
    unused: tuple[MeteredCall, ...] = ()


type Transcribe = Callable[[bytes, str], Awaitable[Heard]]

# What a hearing that was given up had already sent (a peek overtaken by more words, the
# socket gone): `listen` collects it here and meters it, since the provider heard the clip.
CUT_OFF: ContextVar[list[MeteredCall] | None] = ContextVar("speech_cut_off", default=None)
# Gemini counts 32 tokens a second of audio (https://aistudio.google.com/docs/audio, checked
# 2026-11-04); a request given up never says what it used, so this is what it is metered at.
GEMINI_TOKENS_A_SECOND = 32


def listeners(registry: Registry, settings: Settings) -> list[tuple[str, Listener, list[str]]]:
    """The listeners a person's voice may go to, in order, each with its keys (`may_hear`),
    whatever the settings allow the evals."""
    return [
        (name, listener, keys)
        for name, listener in registry.listeners.items()
        if may_hear(listener)
        if (keys := note_slots(api_keys(settings, listener.provider)))
    ]


# A clip the first listener has not heard in this long goes to the rest of the chain as well, and
# the first words back are taken (report 45, I19): Gemini took 2 to 8 s on a clip while the
# person waited (report 42), and Whisper hears one in about one.
HEDGE_S = 2.5
# A first listener that was overtaken or gave no words this many times in a row rests this long,
# so each clip is not made to wait out `HEDGE_S` on it: on 2026-11-04 every free Gemini key
# answered 429, 503 or nothing for a whole trial, and each clip waited 2.5 s for Whisper.
MISSES_TO_REST = 2
REST_S = 120.0


class Rests:
    """The links of a chain of voices or listeners that missed lately: one that missed
    `misses` times in a row rests `rest_s` and the next leads meanwhile; its next answer clears
    the count. Kept per process, like the key pool's rests."""

    def __init__(self, misses: int, rest_s: float = REST_S) -> None:
        self._needed = misses
        self._rest_s = rest_s
        self._missed: dict[str, int] = {}
        self._until: dict[str, float] = {}

    def awake[T: tuple[str, object, object]](self, chain: list[T]) -> list[T]:
        """The chain without its resting links, or the whole chain when all of them rest."""
        now = time.monotonic()
        return [link for link in chain if self._until.get(link[0], 0.0) <= now] or chain

    def answered(self, name: str) -> None:
        self._missed[name] = 0

    def missed(self, name: str) -> None:
        self._missed[name] = self._missed.get(name, 0) + 1
        if self._missed[name] >= self._needed:
            log.warning("%s rests: it missed %d times in a row", name, self._missed[name])
            self._until[name] = time.monotonic() + self._rest_s
            self._missed[name] = 0


def create_transcriber(
    registry: Registry, settings: Settings, http: httpx2.AsyncClient
) -> Transcribe:
    """The app's transcriber: each listener in order, each of its keys in turn, until one
    answers, and the rest of the chain as well once the first is slow (`HEDGE_S`). A refusal for
    size or format is the clip's fault and is not tried again. A first listener that keeps
    missing rests (`MISSES_TO_REST`, `REST_S`), and the next one leads meanwhile."""
    chain = listeners(registry, settings)
    rests = Rests(MISSES_TO_REST)

    async def one(
        name: str, listener: Listener, keys: list[str], audio: bytes, kind: str
    ) -> Heard | None:
        if listener.provider == "google":
            return await _gemini(http, name, listener, rotated(name, keys), audio, kind)
        return await _openai(http, name, listener, keys, audio, kind)

    async def walk(
        links: list[tuple[str, Listener, list[str]]], audio: bytes, kind: str,
        sent: list[tuple[str, Listener]],
    ) -> Heard | None:  # fmt: skip
        for name, listener, keys in links:
            link = (name, listener)
            sent.append(link)  # still here when the request is given up: it was spent
            heard = await one(name, listener, keys, audio, kind)
            sent.remove(link)
            if heard is not None:
                return heard
        return None

    async def transcribe(audio: bytes, kind: str) -> Heard:
        if not chain:
            raise NoListenerError("no listener has a key")
        awake = rests.awake(chain)
        lead = awake[0][0]
        sent: list[tuple[str, Listener]] = []
        try:
            heard = await _hedged(
                walk(awake[:1], audio, kind, sent), walk(awake[1:], audio, kind, sent)
            )
        except asyncio.CancelledError:
            if (cut := CUT_OFF.get()) is not None:
                cut.extend(_given_up(sent, _seconds(audio)))
            raise
        if heard is not None and heard.call.endpoint == lead:
            rests.answered(lead)
        else:
            rests.missed(lead)
        if heard is None:
            raise NotHeardError("no listener answered")
        # The other listener's request, given up when these words came, was spent all the same.
        lost = _given_up(sent, _seconds(audio) or heard.seconds)
        return replace(
            heard,
            call=replace(heard.call, fallback=heard.call.endpoint != chain[0][0]),
            unused=heard.unused + lost,
        )

    return transcribe


def _seconds(audio: bytes) -> float:
    """The length of a wav clip (the live socket's stretches) from its header; 0 for any other
    container, whose length only a listener can tell."""
    try:
        with wave.open(io.BytesIO(audio)) as clip:
            return clip.getnframes() / clip.getframerate()
    except wave.Error, EOFError:
        return 0.0


def _given_up(sent: list[tuple[str, Listener]], seconds: float) -> tuple[MeteredCall, ...]:
    """The requests still out when their hearing ended, metered by the clip's length: Whisper
    bills its minimum when that is not known, and Gemini counts it in tokens, as when it
    answers (free keys cost nothing, but their tokens count against the person's budget)."""
    return tuple(
        MeteredCall(
            tier="stt",
            endpoint=name,
            model=listener.model,
            input_tokens=math.ceil(GEMINI_TOKENS_A_SECOND * seconds)
            if listener.provider == "google"
            else 0,
            cache_read_tokens=0,
            cache_write_tokens=0,
            output_tokens=0,
            cost_usd=Decimal(0)
            if listener.provider == "google"
            else listener.cost(seconds).quantize(Decimal("0.00000001")),
            fallback=False,
            zdr=listener.zdr,
        )
        for name, listener in sent
    )


async def _hedged(
    first: Coroutine[None, None, Heard | None], rest: Coroutine[None, None, Heard | None]
) -> Heard | None:
    """The first listener's words, or the rest's when the first is slow or fails: the rest start
    after `HEDGE_S` or at once on a failure, the first words back win, and when both are back
    the first listener's do. A refused clip raises from either."""
    lead = asyncio.ensure_future(first)
    hedge: asyncio.Future[Heard | None] | None = None
    try:
        done, _ = await asyncio.wait({lead}, timeout=HEDGE_S)
        if done and (heard := lead.result()) is not None:
            return heard
        hedge = asyncio.ensure_future(rest)
        if done:
            return await hedge
        waiting: set[asyncio.Future[Heard | None]] = {lead, hedge}
        while waiting:
            done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
            answers = [f.result() for f in (lead, hedge) if f in done]
            heard, *others = [a for a in answers if a is not None] or [None]
            if heard is not None:
                return replace(heard, unused=tuple(o.call for o in others if o is not None))
        return None
    finally:
        if hedge is None:
            rest.close()  # never started
        for future in (lead, hedge):
            if future is not None and not future.done():
                future.cancel()


async def _openai(
    http: httpx2.AsyncClient, name: str, listener: Listener, keys: list[str], audio: bytes,
    kind: str,
) -> Heard | None:  # fmt: skip
    """The clip heard through an OpenAI-shaped `/audio/transcriptions` (Groq's Whisper); None
    when no key answered."""
    base = BASE_URLS.get(listener.provider)
    if base is None:
        return None
    endpoint = f"{listener.provider}:{listener.model}"
    for key in keys:
        started = time.perf_counter()
        try:
            response = await http.post(
                f"{base}/audio/transcriptions",
                headers={"authorization": f"Bearer {key}"},
                files={"file": (f"said.{KINDS[kind]}", audio, kind)},
                data={
                    "model": listener.model,
                    "response_format": "verbose_json",
                    "prompt": PRIMER,
                },
                timeout=listener.timeout_s,
            )
        except httpx2.HTTPError as exc:
            attempted(endpoint, key, 0, started)
            log.warning("listener %s unreachable: %s", name, type(exc).__name__)
            continue
        attempted(endpoint, key, response.status_code, started)
        if response.status_code in (400, 413, 415, 422):
            raise ValueError("the clip was refused")
        if response.status_code != 200:
            log.warning("listener %s answered %d", name, response.status_code)
            continue
        body = response.json()
        seconds = float(body.get("duration") or 0)
        return Heard(
            text=visible(str(body.get("text") or ""))[0].strip(),
            language=body.get("language"),
            seconds=seconds,
            call=MeteredCall(
                tier="stt",
                endpoint=name,
                model=listener.model,
                input_tokens=0,
                cache_read_tokens=0,
                cache_write_tokens=0,
                output_tokens=0,
                cost_usd=listener.cost(seconds).quantize(Decimal("0.00000001")),
                fallback=False,
                zdr=listener.zdr,
            ),
        )
    return None


async def listen(
    sessions: async_sessionmaker[AsyncSession],
    registry: Registry,
    transcribe: Transcribe,
    user_id: UUID,
    audio: bytes,
    kind: str,
    *,
    plan: str = "free",
) -> Heard:
    """One utterance heard within the person's daily budget and hour (`voice_tries`), and
    metered like a model call."""
    async with user_session(sessions, user_id) as session:
        spent = await spent_today(session, user_id)
        within = await voice_tries.allow(session, user_id, "hear")
    if budget_state(spent, registry.budgets[plan]) == "hard":
        raise BudgetExceededError("daily spend cap reached")
    if not within:
        raise BudgetExceededError("clips heard in the hour")
    attempts: list[Attempt] = []
    cut: list[MeteredCall] = []
    collecting, cutting = ATTEMPTS.set(attempts), CUT_OFF.set(cut)
    try:
        heard = await transcribe(audio, kind)
    except asyncio.CancelledError:
        ATTEMPTS.reset(collecting)
        CUT_OFF.reset(cutting)
        # Given up (more words came, or the socket went): what was sent is metered, shielded
        # so a second cancellation does not lose it.
        await asyncio.shield(_keep_cut(sessions, registry, user_id, cut, attempts))
        raise
    except Exception:
        ATTEMPTS.reset(collecting)
        CUT_OFF.reset(cutting)
        await keep_attempts(sessions, user_id, attempts)
        raise
    ATTEMPTS.reset(collecting)
    CUT_OFF.reset(cutting)
    async with user_session(sessions, user_id) as session:
        await record_calls(session, user_id, [heard.call, *heard.unused], registry.version)
        record_attempts(session, attempts)
    return heard


async def _keep_cut(
    sessions: async_sessionmaker[AsyncSession], registry: Registry, user_id: UUID,
    cut: list[MeteredCall], attempts: list[Attempt],
) -> None:  # fmt: skip
    if cut or attempts:
        async with user_session(sessions, user_id) as session:
            await record_calls(session, user_id, cut, registry.version)
            record_attempts(session, attempts)


async def keep_attempts(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, attempts: list[Attempt]
) -> None:
    """The attempts of a hearing or a sentence that came to nothing: the failures are what
    `ops health` is for."""
    if attempts:
        async with user_session(sessions, user_id) as session:
            record_attempts(session, attempts)


class _Inline(BaseModel):
    data: str = ""


class _Said(BaseModel):
    text: str = ""


class _Part(BaseModel):
    text: str = ""
    inline: _Inline | None = Field(default=None, alias="inlineData")
    # Gemini's transcription models (3.5 Transcribe) answer with the words here and no text
    # (2026-11-05, report 50 section 3).
    said: _Said | None = Field(default=None, alias="audioTranscription")

    @property
    def words(self) -> str:
        return self.text or (self.said.text if self.said else "")


class _Content(BaseModel):
    parts: list[_Part] = []


class _Candidate(BaseModel):
    content: _Content = _Content()


class _Usage(BaseModel):
    prompt: int = Field(default=0, alias="promptTokenCount")
    written: int = Field(default=0, alias="candidatesTokenCount")


class GeminiAnswer(BaseModel):
    """What `generateContent` answers, as much of it as speech reads."""

    candidates: list[_Candidate] = []
    usage: _Usage = Field(default_factory=_Usage, alias="usageMetadata")

    @property
    def parts(self) -> list[_Part]:
        return self.candidates[0].content.parts if self.candidates else []


# A busy free key answers 429 or 503; a few more are tried before the next listener, so one
# request never walks all of them while the person waits, and never past its budget: Gemini's
# whole share of hearing one clip, or of saying one sentence, after which the next in line does.
GEMINI_TRIES = 4
HEAR_BUDGET_S = 12.0


async def _gemini(
    http: httpx2.AsyncClient, name: str, listener: Listener, keys: list[str], audio: bytes,
    kind: str,
) -> Heard | None:  # fmt: skip
    """The clip heard by a Gemini model through `generateContent`; None when no key answered."""
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "inlineData": {
                            "mimeType": GEMINI_KINDS.get(kind, kind),
                            "data": base64.b64encode(audio).decode(),
                        }
                    },
                    {"text": HEAR},
                ],
            }
        ],
        "generationConfig": {"temperature": 0},
    }
    ends = time.monotonic() + HEAR_BUDGET_S
    for key in keys[:GEMINI_TRIES]:
        left = ends - time.monotonic()
        if left <= 0:
            break
        started = time.perf_counter()
        try:
            response = await http.post(
                f"{GEMINI}/models/{listener.model}:generateContent",
                headers={"x-goog-api-key": key},
                json=body,
                timeout=min(listener.timeout_s, left),
            )
        except httpx2.HTTPError as exc:
            attempted(f"google:{listener.model}", key, 0, started)
            log.warning("listener %s unreachable: %s", name, type(exc).__name__)
            continue
        attempted(f"google:{listener.model}", key, response.status_code, started)
        if response.status_code == 400:
            # Google answers 400 for a bad or disabled key as well as for the clip, so the next
            # listener hears it rather than nobody (report 42).
            log.warning("listener %s answered 400", name)
            return None
        if response.status_code in (413, 415, 422):
            raise ValueError("the clip was refused")
        if response.status_code != 200:
            log.warning("listener %s answered %d", name, response.status_code)
            refused(key, response.status_code)
            continue
        answer = GeminiAnswer.model_validate(response.json())
        text = "".join(p.words for p in answer.parts)
        return Heard(
            text=visible(text)[0].strip(),
            language=None,
            seconds=0.0,
            call=MeteredCall(
                tier="stt",
                endpoint=name,
                model=listener.model,
                input_tokens=answer.usage.prompt,
                cache_read_tokens=0,
                cache_write_tokens=0,
                output_tokens=answer.usage.written,
                cost_usd=Decimal(0),
                fallback=False,
                zdr=listener.zdr,
            ),
        )
    return None
