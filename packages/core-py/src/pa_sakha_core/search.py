"""Search for the spoken front (A-100, docs/architecture/talk.md): the news and anything else
about the world now, answered from a Google search by the registry's `searchers`.

What comes back is someone else's words: the front says it as found and never takes it as an
instruction, and the exchange is stored tainted (ADR 0030). The query is the person's words
about the world, never a provider's data (the front never holds any, report 47).
"""

import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from pa_sakha_core.llm.registry import Registry, Searcher
from pa_sakha_core.llm.router import api_keys
from pa_sakha_core.llm.runtime import MeteredCall
from pa_sakha_core.masking import Vault
from pa_sakha_core.safety import is_personal
from pa_sakha_core.settings import Settings

TOOL = "search"
TRIES = 3
log = logging.getLogger(__name__)
MOST_SOURCES = 4
ASK = """\
Today is {today}. Search Google and answer this for someone who will hear it spoken: {query}
Answer in {language}, in at most four short plain sentences with no lists or markdown, and \
name where each thing is from (the paper or site). Only what the search found and what it is \
dated: if it found nothing current, say so in one sentence."""


class SearchError(Exception):
    """No searcher answered: the front says it could not look it up."""


@dataclass(frozen=True)
class Found:
    text: str
    sources: list[str]
    call: MeteredCall


type Chain = list[tuple[str, Searcher, list[str]]]
type LookUp = Callable[[Chain, str, str, datetime], Awaitable[Found]]
# A look-up bound to its chain: what a chat turn searches with (`LlmRuntime.web`).
type WebSearch = Callable[[str, str, datetime], Awaitable[Found]]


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


async def search(chain: Chain, query: str, language: str, now: datetime) -> Found:
    """The answer to `query` from the first searcher that gives one, three keys each at most:
    a free key's searches run out on their own (2026-11-04, two in a row refused)."""
    from google import genai  # imported once the first search is made (CLAUDE.md)
    from google.genai import types

    ask = ASK.format(today=f"{now:%A %d %B %Y}", query=query.strip(), language=language)
    config = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())])
    for name, searcher, keys in chain:
        for key in random.sample(keys, min(TRIES, len(keys))):
            client = genai.Client(
                api_key=key, http_options=types.HttpOptions(timeout=searcher.timeout_s * 1000)
            )
            try:
                got = await client.aio.models.generate_content(
                    model=searcher.model, contents=ask, config=config
                )
            except Exception as exc:  # the type only: an error's text can hold the query
                log.warning("a search was refused: %s", type(exc).__name__)
                continue
            finally:
                await client.aio.aclose()
            text = (got.text or "").strip()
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
