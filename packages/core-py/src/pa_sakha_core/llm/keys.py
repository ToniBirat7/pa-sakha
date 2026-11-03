"""Several API keys for one endpoint, taken in turn.

Free tiers limit requests per project (Gemini) or organization (Groq), not per key, so keys
from one project share a quota; only keys from different projects add capacity. Each request
starts on the next key. A key that answers 429 rests until its window has likely passed, and
a key the provider rejects, or whose project has run out of prepaid credit, rests for a day.
A key whose project spent its day's requests rests until the provider's day turns.
Anything else, including the 503 a model returns under load, is the model's problem rather
than the key's: it goes straight to the caller, so the tier's fallback chain moves on. So
does a request that times out or loses its connection, which some provider SDKs raise as a
bare transport error that a fallback chain would not catch.

An endpoint with a published limit of tokens a minute (`Limits.tpm`, Groq's 8,000) is not sent
a request that cannot fit: each key keeps the tokens it was sent in the last minute, and a key
without room for the request's estimate is passed over before anything is sent (report 45, I2).
A request larger than a whole minute goes on at once as a 413, one that only does not fit this
minute as a 429; both are capacity to the chain, so the turn moves on or is held.

A request that gets no answer at all costs its whole timeout. After two in a row the endpoint
itself rests for a few minutes: the chain passes it at once, and the first request after the
rest is the probe that wakes it or sends it back to rest.
"""

import asyncio
import json
import re
import time
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

import httpx2
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ModelResponseStreamEvent,
)
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import RunContext
from pydantic_ai.usage import RequestUsage

MINUTE = 60.0
HOUR = 3600.0
DAY = 86400.0
WAITS = 6  # rounds an eval waits for resting keys before it gives up; the app never waits
SILENT_TRIP = 2  # requests in a row with no answer before the endpoint rests
ENDPOINT_REST = 5 * MINUTE
# A 429 that names no quota and no wait, from this many keys in a row, is a limit the keys
# share: the rest of them would answer the same. On 2026-10-14 every one of 42 free Gemini keys
# answered so after about 120,000 input tokens in a minute, and a fresh key answered 35 s
# later; a request that asked each key in turn spent 40 requests and half a minute learning it.
SHARED_TRIP = 3
SHARED_REST = 30.0
# Characters to a token: report 45 section 2 counted 12,964 characters of tool definitions as
# 3,550 tokens (3.65); a little under that, so the estimate errs large. Devanagari takes more
# tokens a character, and the window's record of what each answer used corrects for it.
CHARS_PER_TOKEN = 3.5
# Tokens left for the answer, which the provider counts against the same minute.
ANSWER_TOKENS = 500


def estimate(messages: Sequence[ModelMessage], params: ModelRequestParameters) -> int:
    """About how many tokens a request will count against its endpoint's minute: its
    instructions, messages, tool definitions and room for the answer."""
    chars = 0
    for message in messages:
        if isinstance(message, ModelRequest):
            chars += len(message.instructions or "")
        for part in message.parts:
            content: object = getattr(part, "content", None)
            if content is not None:
                chars += len(content) if isinstance(content, str) else len(str(content))
            args: object = getattr(part, "args", None)
            if args is not None:
                chars += len(args) if isinstance(args, str) else len(json.dumps(args))
    for tool in (*params.function_tools, *params.output_tools):
        chars += len(tool.name) + len(tool.description or "")
        chars += len(json.dumps(tool.parameters_json_schema))
    return int(chars / CHARS_PER_TOKEN) + ANSWER_TOKENS


# Gemini's requests-per-day quotas "reset at midnight Pacific time"
# (https://ai.google.dev/gemini-api/docs/rate-limits, checked 2026-10-01).
GEMINI_DAY = ZoneInfo("America/Los_Angeles")


def until_gemini_day_turns(now: datetime | None = None) -> float:
    """Seconds until the next midnight Pacific, when a spent daily quota is whole again."""
    here = (now or datetime.now(UTC)).astimezone(GEMINI_DAY)
    midnight = (here + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (midnight - here).total_seconds()


def rest_for(exc: ModelHTTPError, now: datetime | None = None) -> float | None:
    """How long a key rests after this error; None when the key is not at fault."""
    if exc.status_code in (401, 402, 403):
        return DAY
    if exc.status_code != 429:
        return None
    if exc.retry_after is not None:
        return exc.retry_after
    # Gemini names the exhausted quota, for example GenerateRequestsPerDayPerProjectPerModel,
    # and says when to retry in the body ("retryDelay": "37s").
    # A spent day is spent until the day turns: asking again every hour cost a request per
    # key per hour and answered none (830 rate-limited attempts in one eval day).
    body = str(exc.body)
    if "PerDay" in body:
        return until_gemini_day_turns(now)
    delay = re.search(r"retryDelay['\"]?:\s*['\"](\d+(?:\.\d+)?)s", body)
    return float(delay.group(1)) if delay else MINUTE


def names_no_quota(exc: ModelHTTPError) -> bool:
    """A 429 with nothing to say whose limit it is or when it ends."""
    body = str(exc.body)
    return (
        exc.status_code == 429
        and exc.retry_after is None
        and not re.search(r"quota(?:Id|Metric)|retryDelay|Per(?:Day|Minute)", body)
    )


def _busy(exc: BaseException) -> bool:
    return isinstance(exc, ModelHTTPError) and exc.status_code in (429, 503, 504, 529)


# What Groq's 400 says when the model answered but broke its tool call, or answered in text
# where the typed reply is a forced tool call (gpt-oss in Maya's run, report 45 section 3.2).
FUMBLES = ("tool_use_failed", "Tool call validation failed", "Tool choice is required")


def _fumbled(exc: BaseException) -> bool:
    """The model answered but broke its tool call: the same request usually works on another
    try."""
    return (
        isinstance(exc, ModelHTTPError)
        and exc.status_code == 400
        and any(f in str(exc.body) for f in FUMBLES)
    )


def _shut(exc: BaseException) -> bool:
    """The provider refuses the key itself (401, 402, 403): it rests a day and answers nothing
    until then, whatever was asked. Or the request is larger than the endpoint takes in a minute
    (Groq's 413 "Request too large ... on tokens per minute"): that endpoint cannot answer it,
    but another one may later."""
    return isinstance(exc, ModelHTTPError) and exc.status_code in (401, 402, 403, 413)


def out_of_capacity(exc: BaseException) -> bool:
    """Every model the request tried was rate limited, overloaded or timed out on its side
    (429, 503, 504, 529), or at least one was and the rest fumbled a tool call, had their key
    refused or found the request too large: the same request works later, so work that can
    wait is held rather than failed.
    (In the Sunita run a dump was lost for good when gpt-oss fumbled while every other model
    was out of quota; on 2026-10-20 a year's memory reading ended on a dump whose last route,
    the billed Gemini key Google blocks, answered 403; in Maya's run on 2026-11-03 two chat
    turns raised on Qwen's 413, gpt-oss's text answer and a resting key.)"""
    leaves = _leaves(exc)
    return any(_busy(e) for e in leaves) and all(
        _busy(e) or _fumbled(e) or _shut(e) for e in leaves
    )


def _leaves(exc: BaseException) -> list[BaseException]:
    if isinstance(exc, BaseExceptionGroup):
        group = cast(BaseExceptionGroup[BaseException], exc)
        inner: tuple[BaseException, ...] = group.exceptions
        return [leaf for e in inner for leaf in _leaves(e)]
    return [exc]


@dataclass(frozen=True)
class Attempt:
    """One request to one key: no content, no user; what the ops health report reads."""

    endpoint: str  # "provider:model"
    slot: int  # the key's position in its list, never the key
    status: int  # the HTTP status; 200 answered, 0 for a transport failure
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0


# The attempts of the model run in progress; LlmRuntime collects and stores them.
ATTEMPTS: ContextVar[list[Attempt] | None] = ContextVar("attempts", default=None)
# Seconds the request in progress spent waiting for a resting key. Only evals wait (the app's
# `wait_s` is 0), and the wait measures the free tier's limit, not the code: the eval gate
# leaves it out of its latency.
WAITED: ContextVar[list[float] | None] = ContextVar("waited", default=None)


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _note(attempt: Attempt) -> None:
    if (collected := ATTEMPTS.get()) is not None:
        collected.append(attempt)


class KeyPool:
    """Which key goes next, and which keys are resting. One pool per endpoint, shared by
    every model built for it, so parallel runs spread over the keys together.

    `wait_s`: how long a request may wait for the first resting key when every key rests.
    The app keeps 0 and fails over to the next endpoint at once; evals wait out a per-minute
    limit instead of failing every case until it resets."""

    def __init__(
        self,
        size: int,
        clock: Callable[[], float] = time.monotonic,
        wait_s: float = 0.0,
        pace_s: float = 0.0,
        tpm: int | None = None,
    ) -> None:
        if size < 1:
            raise ValueError("a key pool needs at least one key")
        self._resting_until = [0.0] * size
        self.tpm = tpm
        # Per key: [when, tokens] for each request of the last minute; a request in flight
        # holds its estimate until its answer says what it used.
        self._sent: list[list[list[float]]] = [[] for _ in range(size)]
        self._next = 0
        self._clock = clock
        self.wait_s = wait_s
        self.pace_s = pace_s
        self._last_sent = float("-inf")
        self._pacing: asyncio.Lock | None = None
        self._silent = 0
        self._closed_until = 0.0

    async def paced(self) -> None:
        """Evals only (`pace_s`): requests to the endpoint at least `pace_s` apart, so a run
        stays under the keys' shared limit instead of meeting it (item 33 of 2026-10-14's log:
        two trials lost cases to it). The wait is noted in `WAITED`, out of latency."""
        if self.pace_s <= 0:
            return
        if self._pacing is None:
            self._pacing = asyncio.Lock()
        async with self._pacing:
            wait = self._last_sent + self.pace_s - self._clock()
            if wait > 0:
                if (waited := WAITED.get()) is not None:
                    waited.append(wait)
                await asyncio.sleep(wait)
            self._last_sent = self._clock()

    def order(self) -> list[int]:
        """The keys to try for one request: the ones not resting, starting after the last
        request's first key."""
        size = len(self._resting_until)
        start, self._next = self._next, (self._next + 1) % size
        now = self._clock()
        turn = [(start + i) % size for i in range(size)]
        return [k for k in turn if self._resting_until[k] <= now]

    def rest(self, key: int, seconds: float) -> None:
        self._resting_until[key] = max(self._resting_until[key], self._clock() + seconds)

    def rest_all(self, seconds: float) -> None:
        for key in range(len(self._resting_until)):
            self.rest(key, seconds)

    def fits(self, need: int) -> bool:
        """Whether a request of `need` tokens fits in a minute of this endpoint at all."""
        return self.tpm is None or need <= self.tpm

    def _window(self, key: int) -> list[list[float]]:
        now = self._clock()
        self._sent[key] = [s for s in self._sent[key] if now - s[0] < MINUTE]
        return self._sent[key]

    def room(self, key: int, need: int) -> bool:
        """Whether the key has room for `need` more tokens in the last minute."""
        return self.tpm is None or sum(n for _, n in self._window(key)) + need <= self.tpm

    def _room_in(self, key: int, need: int) -> float:
        """Seconds until `key` has room for `need` tokens; infinite when it never will."""
        if self.tpm is None:
            return 0.0
        now = self._clock()
        used, wait = sum(n for _, n in self._window(key)), 0.0
        for at, n in self._sent[key]:
            if used + need <= self.tpm:
                break
            used, wait = used - n, at + MINUTE - now
        return max(0.0, wait) if used + need <= self.tpm else float("inf")

    def room_in(self, need: int) -> float:
        """Seconds until some key is rested and has room for `need` tokens."""
        now = self._clock()
        return min(
            max(self._resting_until[k] - now, self._room_in(k, need), 0.0)
            for k in range(len(self._sent))
        )

    def hold(self, key: int, need: int) -> list[float]:
        """A request of about `need` tokens is sent on `key`."""
        held = [self._clock(), float(need)]
        if self.tpm is not None:
            self._sent[key].append(held)
        return held

    @staticmethod
    def used(held: list[float], tokens: int) -> None:
        """The answer says what the request used; its estimate is replaced."""
        if tokens > 0:
            held[1] = float(tokens)

    def ready_in(self) -> float:
        """Seconds until the first resting key is back; 0 when one is ready now."""
        return max(0.0, min(self._resting_until) - self._clock())

    def unanswered(self) -> None:
        """A request timed out or lost its connection. The count is not cleared by the rest,
        so a probe that also gets no answer sends the endpoint straight back to rest."""
        self._silent += 1
        if self._silent >= SILENT_TRIP:
            self._closed_until = self._clock() + ENDPOINT_REST

    def answered(self) -> None:
        """The endpoint answered, with a reply or an error of its own."""
        self._silent = 0

    def closed(self) -> bool:
        """Whether the endpoint rests after requests that got no answer."""
        return self._closed_until > self._clock()


class Watched:
    """A stream that remembers the error it broke with. A provider can fail after its stream
    has opened (Groq reports a tool call it could not make as the stream's last event); the
    error is raised to whoever reads the stream and never passes back through the model that
    opened it, so without this the attempt would be recorded as answered."""

    def __init__(self, stream: StreamedResponse) -> None:
        self._stream = stream
        self._events: AsyncIterator[ModelResponseStreamEvent] | None = None
        self.broke: Exception | None = None

    def __aiter__(self) -> AsyncIterator[ModelResponseStreamEvent]:
        if self._events is None:
            self._events = self._read()
        return self._events

    async def _read(self) -> AsyncIterator[ModelResponseStreamEvent]:
        try:
            async for event in self._stream:
                yield event
        except Exception as exc:
            self.broke = exc
            raise

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)


class RotatingModel(WrapperModel):
    """One model per key behind a pool; requests go to the next key that is not resting. The
    router wraps every endpoint in one, even with a single key, so every endpoint fails over
    the same way."""

    def __init__(self, models: Sequence[Model], pool: KeyPool, label: str = "") -> None:
        super().__init__(models[0])
        self.models = list(models)
        self.pool = pool
        self.endpoint = label or models[0].model_name

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        if self.pool.closed():
            raise ModelHTTPError(503, self.model_name, "resting after requests with no answer")
        need = self._fits(messages, model_request_parameters)
        await self.pool.paced()
        last: ModelHTTPError | None = None
        for _ in range(WAITS + 1):
            together, crowded = 0, False
            for key in self.pool.order():
                if not self.pool.room(key, need):
                    crowded = True
                    continue
                started = time.monotonic()
                held = self.pool.hold(key, need)
                try:
                    response = await self.models[key].request(
                        messages, model_settings, model_request_parameters
                    )
                except ModelHTTPError as exc:
                    self._refused(key, exc, started)
                    last = exc
                    together = together + 1 if names_no_quota(exc) else 0
                    if together >= SHARED_TRIP:
                        self.pool.rest_all(SHARED_REST)
                        break
                except (httpx2.TransportError, ModelAPIError) as exc:
                    raise self._silent(key, exc, started) from exc
                else:
                    self.pool.used(held, response.usage.input_tokens + response.usage.output_tokens)
                    self._answered(key, response.usage, started)
                    return response
            wait = self._wait(crowded, need)
            if wait > self.pool.wait_s:
                break
            if (waited := WAITED.get()) is not None:
                waited.append(wait)
            await asyncio.sleep(wait)
        raise last or self._crowded()

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        """A stream is opened the way a request is made: on the next key, moving to another
        when a key is refused, giving the chain the error when none is left. Once it is open
        it stays on its key, since part of the answer may already be on someone's screen; what
        goes wrong after that is noted and goes to the caller."""
        if self.pool.closed():
            raise ModelHTTPError(503, self.model_name, "resting after requests with no answer")
        need = self._fits(messages, model_request_parameters)
        await self.pool.paced()
        last: ModelHTTPError | None = None
        for _ in range(WAITS + 1):
            together, crowded = 0, False
            for key in self.pool.order():
                if not self.pool.room(key, need):
                    crowded = True
                    continue
                started = time.monotonic()
                held = self.pool.hold(key, need)
                async with AsyncExitStack() as stack:
                    try:
                        stream = await stack.enter_async_context(
                            self.models[key].request_stream(
                                messages, model_settings, model_request_parameters, run_context
                            )
                        )
                    except ModelHTTPError as exc:
                        self._refused(key, exc, started)
                        last = exc
                        together = together + 1 if names_no_quota(exc) else 0
                        if together >= SHARED_TRIP:
                            self.pool.rest_all(SHARED_REST)
                            break
                        continue
                    except (httpx2.TransportError, ModelAPIError) as exc:
                        raise self._silent(key, exc, started) from exc
                    watched = Watched(stream)
                    try:
                        yield cast(StreamedResponse, watched)
                    except ModelHTTPError as exc:
                        self._refused(key, exc, started)
                        raise
                    except (httpx2.TransportError, ModelAPIError) as exc:
                        raise self._silent(key, exc, started) from exc
                    if watched.broke is None:
                        self.pool.used(held, stream.usage.input_tokens + stream.usage.output_tokens)
                        self._answered(key, stream.usage, started)
                    else:  # it broke while it was read, and its reader went on without it
                        self._broke(key, watched.broke, started)
                    return
            wait = self._wait(crowded, need)
            if wait > self.pool.wait_s:
                break
            if (waited := WAITED.get()) is not None:
                waited.append(wait)
            await asyncio.sleep(wait)
        raise last or self._crowded()

    def _fits(self, messages: list[ModelMessage], params: ModelRequestParameters) -> int:
        need = estimate(messages, params)
        if not self.pool.fits(need):
            raise ModelHTTPError(
                413, self.model_name, f"about {need} tokens, more than a minute of this endpoint"
            )
        return need

    def _wait(self, crowded: bool, need: int) -> float:
        """How long until a key could take the request: rested, or with room in its minute."""
        return self.pool.room_in(need) if crowded else self.pool.ready_in()

    def _crowded(self) -> ModelHTTPError:
        return ModelHTTPError(429, self.model_name, "no key has room for this request now")

    def _answered(self, key: int, usage: RequestUsage, started: float) -> None:
        self.pool.answered()
        _note(Attempt(self.endpoint, key, 200, _ms(started), usage.input_tokens,
                      usage.output_tokens))  # fmt: skip

    def _refused(self, key: int, exc: ModelHTTPError, started: float) -> None:
        """The provider answered with an error: the key rests when the error is the key's,
        and anything else goes to the caller."""
        _note(Attempt(self.endpoint, key, exc.status_code, _ms(started)))
        self.pool.answered()
        seconds = rest_for(exc)
        if seconds is None:
            raise exc
        self.pool.rest(key, seconds)

    def _broke(self, key: int, exc: Exception, started: float) -> None:
        """A stream that failed after it opened: an error the provider sent as an event counts
        as its answer, anything else as no answer at all."""
        body: object = getattr(exc, "body", None)
        inside = (
            cast(dict[str, object], body).get("status_code") if isinstance(body, dict) else None
        )
        status = getattr(exc, "status_code", None) or inside
        if isinstance(status, int):
            _note(Attempt(self.endpoint, key, status, _ms(started)))
            self.pool.answered()
        else:
            self._silent(key, exc, started)

    def _silent(self, key: int, exc: Exception, started: float) -> ModelAPIError:
        """No answer at all: a bare transport error from one SDK, the library's own error
        from another. Returned as the library's, which a fallback chain catches."""
        _note(Attempt(self.endpoint, key, 0, _ms(started)))
        self.pool.unanswered()
        if isinstance(exc, ModelAPIError):
            return exc
        return ModelAPIError(self.model_name, f"{type(exc).__name__}")
