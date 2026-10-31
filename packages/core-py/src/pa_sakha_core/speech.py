"""What the person said aloud, as text (ADR 0035): one utterance's audio to a listener in the
registry that keeps nothing. The audio lives in memory for the request and is never stored or
logged; the words go on as the person's own, through the same turn as typed words."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

import httpx2
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from pa_sakha_core.db.session import user_session
from pa_sakha_core.llm.registry import Listener, Registry
from pa_sakha_core.llm.router import BASE_URLS, api_keys
from pa_sakha_core.llm.runtime import (
    BudgetExceededError,
    MeteredCall,
    budget_state,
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

# Words in each way of writing, given to Whisper as the text before the clip. Without them a
# romanised Nepali utterance was taken for English and came back reworded ("Call Sita at
# 9.00 AM"), and Devanagari came back misspelt (trial of 2026-10-31). Fixed text, never the
# person's own.
PRIMER = "Bholi bihana Sita didi lai phone garnu chha. भोलि बिहान। Kal subah call karna hai."


class NotHeardError(RuntimeError):
    """No listener could be reached; the person is told to try again or type."""


class NoListenerError(NotHeardError):
    """No listener that keeps nothing has a key: the microphone is off."""


@dataclass(frozen=True)
class Heard:
    text: str
    language: str | None
    seconds: float
    call: MeteredCall


type Transcribe = Callable[[bytes, str], Awaitable[Heard]]


def listeners(registry: Registry, settings: Settings) -> list[tuple[str, Listener, list[str]]]:
    """The listeners a person's voice may go to, in order, each with its keys: only those that
    keep nothing and do not train, whatever the settings allow the evals."""
    return [
        (name, listener, keys)
        for name, listener in registry.listeners.items()
        if listener.zdr and not listener.trains
        if (keys := api_keys(settings, listener.provider))
    ]


def create_transcriber(
    registry: Registry, settings: Settings, http: httpx2.AsyncClient
) -> Transcribe:
    """The app's transcriber: each listener in order, each of its keys in turn, until one
    answers. A refusal for size or format is the clip's fault and is not tried again."""
    chain = listeners(registry, settings)

    async def transcribe(audio: bytes, kind: str) -> Heard:
        if not chain:
            raise NoListenerError("no zero-retention listener has a key")
        suffix = KINDS[kind]
        for name, listener, keys in chain:
            base = BASE_URLS.get(listener.provider)
            if base is None:
                continue
            for key in keys:
                try:
                    response = await http.post(
                        f"{base}/audio/transcriptions",
                        headers={"authorization": f"Bearer {key}"},
                        files={"file": (f"said.{suffix}", audio, kind)},
                        data={
                            "model": listener.model,
                            "response_format": "verbose_json",
                            "prompt": PRIMER,
                        },
                        timeout=listener.timeout_s,
                    )
                except httpx2.HTTPError as exc:
                    log.warning("listener %s unreachable: %s", name, type(exc).__name__)
                    continue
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
                        fallback=name != chain[0][0],
                        zdr=listener.zdr,
                    ),
                )
        raise NotHeardError("no listener answered")

    return transcribe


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
    """One utterance heard within the person's daily budget and metered like a model call."""
    async with user_session(sessions, user_id) as session:
        spent = await spent_today(session, user_id)
    if budget_state(spent, registry.budgets[plan]) == "hard":
        raise BudgetExceededError("daily spend cap reached")
    heard = await transcribe(audio, kind)
    async with user_session(sessions, user_id) as session:
        await record_calls(session, user_id, [heard.call], registry.version)
    return heard
