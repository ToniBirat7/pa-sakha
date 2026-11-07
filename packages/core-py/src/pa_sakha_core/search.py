"""Search for the spoken front (A-100, docs/architecture/talk.md): the news and anything else
about the world now, answered from a Google search by the registry's `searchers`.

What comes back is someone else's words: the front says it as found and never takes it as an
instruction, and the exchange is stored tainted (ADR 0030). The query is the person's words
about the world, never a provider's data (the front never holds any, report 47).
"""

import logging
import random
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from pa_sakha_core.links import LinkFetcher
from pa_sakha_core.llm.keys import DAY, MINUTE, KeyPool, until_gemini_day_turns
from pa_sakha_core.llm.registry import Registry, Searcher
from pa_sakha_core.llm.router import api_keys
from pa_sakha_core.llm.runtime import MeteredCall
from pa_sakha_core.masking import Vault
from pa_sakha_core.safety import is_personal
from pa_sakha_core.settings import Settings

TOOL = "search"
TRIES = 3
# Keys Google refuses a searcher outright are tried at most this many times in one search, on
# top of TRIES: on 2026-11-05, 30 of the 42 free keys answered 2.5 Flash (and 2.5 Flash-Lite)
# with 404 "no longer available to new users", 402 or 403, so three keys drawn at random all
# failed about a third of the time (report 49 section 5.2). A refusal costs about half a second,
# and a refused key rests for the day, so only a process's first searches meet them; five in a
# row would end one in six of the first searches, ten end one in fifty.
REFUSED_TRIES = 10
log = logging.getLogger(__name__)
MOST_SOURCES = 4
ASK = """\
Today is {today}. Search Google and answer this for someone who will hear it spoken: {query}
Answer in {language}, in at most four short plain sentences with no lists or markdown, and \
name where each thing is from (the paper or site). Only what the search found and what it is \
dated: if it found nothing current, say so in one sentence."""


# Markers 2.5 Flash sometimes writes into the answer itself, as "[cite: २, ४]" or
# "[cite: 1]", when the response carries no grounding chunks (2026-11-05): the front would read
# them aloud.
_CITES = re.compile(r"\s*\[cite:[^\]]*\]")


class SearchError(Exception):
    """No searcher answered: the front says it could not look it up."""


@dataclass(frozen=True)
class Found:
    text: str
    sources: list[str]
    call: MeteredCall


type Chain = list[tuple[str, Searcher, list[str]]]
type LookUp = Callable[[Chain, str, str, datetime], Awaitable[Found]]


def withheld(query: str) -> str | None:
    """Why `query` may not go to a searcher, which trains on what it gets (A-100): it holds a
    figure the masker knows (the front hears them as said), or the person's intimate life.
    None when it may go."""
    if Vault().mask(query) != query:
        return "figures"
    if is_personal(query):
        return "personal"
    return None


def may_search(searcher: Searcher) -> bool:
    """As for a front (`front.may_front`)."""
    return (searcher.zdr and not searcher.trains) or searcher.allowed_by is not None


def searchers(registry: Registry, settings: Settings) -> Chain:
    return [
        (name, searcher, keys)
        for name, searcher in registry.searchers.items()
        if may_search(searcher)
        if (keys := api_keys(settings, "google"))
    ]


# Each searcher's keys share one pool in the process, as an endpoint's do (`llm.keys`), so a
# key Google refused rests and the next search does not ask it again; in an order drawn once,
# since the refused keys ran together (the first nine) and every process's first search,
# starting at the first key, failed on them.
_pools: dict[tuple[str, int], tuple[KeyPool, list[int]]] = {}


def _rest(exc: Exception) -> float | None:
    """How long a key rests after a search failed on it; None when the key is not at fault."""
    code = getattr(exc, "code", None)
    if code in (401, 402, 403, 404) or (code == 400 and "API_KEY_INVALID" in str(exc)):
        return DAY  # the key's project may not use the model, pays and has no credit, or the
        # key was deleted or has expired (Gemini answers that with 400)
    if code == 429:
        return until_gemini_day_turns() if "PerDay" in str(exc) else MINUTE
    return None


async def search(chain: Chain, query: str, language: str, now: datetime) -> Found:
    """The answer to `query` from the first searcher that gives one, three keys each at most,
    not counting keys Google refused: a free key's searches run out on their own (2026-11-04,
    two in a row refused), and most free keys may not use the searcher's model at all."""
    from google import genai  # imported once the first search is made (CLAUDE.md)
    from google.genai import types

    ask = ASK.format(today=f"{now:%A %d %B %Y}", query=query.strip(), language=language)
    for name, searcher, keys in chain:
        thinking = None
        if searcher.thinking_budget is not None:
            thinking = types.ThinkingConfig(thinking_budget=searcher.thinking_budget)
        elif searcher.thinking_level is not None:
            level = types.ThinkingLevel(searcher.thinking_level)
            thinking = types.ThinkingConfig(thinking_level=level)
        config = types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())], thinking_config=thinking
        )
        pool, order = _pools.setdefault(
            (name, len(keys)), (KeyPool(len(keys)), random.sample(range(len(keys)), len(keys)))
        )
        tried = refused = 0
        for slot in pool.order():
            if tried == TRIES or refused == REFUSED_TRIES:
                break
            client = genai.Client(
                api_key=keys[order[slot]],
                http_options=types.HttpOptions(timeout=searcher.timeout_s * 1000),
            )
            try:
                got = await client.aio.models.generate_content(
                    model=searcher.model, contents=ask, config=config
                )
            except Exception as exc:  # the type only: an error's text can hold the query
                log.warning(
                    "a search was refused: %s %s", type(exc).__name__, getattr(exc, "code", "")
                )
                if (rest := _rest(exc)) is not None:
                    pool.rest(slot, rest)
                if rest == DAY:
                    refused += 1
                else:
                    tried += 1
                continue
            finally:
                await client.aio.aclose()
            tried += 1
            text = _CITES.sub("", got.text or "").strip()
            if not text:
                continue
            return Found(text, _sources(got), _metered(name, searcher, got))
    raise SearchError


def _sources(got: Any) -> list[str]:
    meta = got.candidates[0].grounding_metadata if got.candidates else None
    chunks: list[Any] = (meta.grounding_chunks or []) if meta is not None else []
    seen: list[str] = []
    for chunk in chunks:
        web = getattr(chunk, "web", None)
        title = str(getattr(web, "title", "") or "").strip()
        if title and title not in seen:
            seen.append(title)
    return seen[:MOST_SOURCES]


def _metered(name: str, searcher: Searcher, got: Any) -> MeteredCall:
    usage = got.usage_metadata
    tokens_in = (usage.prompt_token_count or 0) if usage else 0
    tokens_out = (usage.candidates_token_count or 0) if usage else 0
    return MeteredCall(
        tier="search", endpoint=name, model=searcher.model, input_tokens=tokens_in,
        cache_read_tokens=0, cache_write_tokens=0, output_tokens=tokens_out,
        cost_usd=searcher.cost(tokens_in, tokens_out).quantize(Decimal("0.00000001")),
        fallback=False, zdr=searcher.zdr,
    )  # fmt: skip


@dataclass(frozen=True)
class Researcher:
    """The brain's way to the web (the evening replan's step 4.0, 2026-11-07): the registry's
    searchers and the search itself, which tests and the e2e server replace with a fake. A
    chain with no key answers `SearchError`, as a search that found nothing does. `fetch`
    reads one page at an address the user gave (`links.fetch`, step 4.0c), None where the
    brain may not reach the web."""

    chain: Chain
    look_up: LookUp = search
    fetch: LinkFetcher | None = None

    async def __call__(self, query: str, language: str, now: datetime) -> Found:
        return await self.look_up(self.chain, query, language, now)
