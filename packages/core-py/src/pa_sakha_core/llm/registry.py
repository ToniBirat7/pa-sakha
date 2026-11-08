import hashlib
import json
import re
import tomllib
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, Field, HttpUrl, NonNegativeInt, PositiveInt, model_validator
from pydantic_ai.usage import RequestUsage, RunUsage

type Tier = Literal["decider", "fast", "agent", "deep", "batch", "vision", "extract"]
type ProviderName = Literal[
    "anthropic",
    "openai",
    "google",
    "google_paid",
    "deepseek",
    "typesafe",
    "groq",
    "mistral",
    "cerebras",
    "nvidia",
]
TIERS: tuple[Tier, ...] = ("decider", "fast", "agent", "deep", "batch", "vision", "extract")
_MILLION = Decimal(1_000_000)
# Providers may report a dated snapshot of a model, for example claude-sonnet-5-20260901.
_DATED_SUFFIX = r"(-\d{4}-?\d{2}-?\d{2})?"


class Price(BaseModel, frozen=True):
    """USD per million tokens."""

    input: Decimal = Field(ge=0)
    output: Decimal = Field(ge=0)
    cache_read: Decimal = Field(default=Decimal(0), ge=0)
    cache_write: Decimal = Field(default=Decimal(0), ge=0)


class Limits(BaseModel, frozen=True):
    """A provider's published caps for one key's project or organization (free tiers)."""

    rpm: PositiveInt | None = None
    rpd: PositiveInt | None = None
    tpm: PositiveInt | None = None
    tpd: PositiveInt | None = None


class Endpoint(BaseModel, frozen=True):
    provider: ProviderName
    model: str
    price: Price
    context_window: PositiveInt
    max_input_tokens: PositiveInt | None = None
    reports_as: str | None = None  # regex for the names an alias resolves to (jev-latest)
    timeout_s: PositiveInt | None = None  # a request slower than this fails over (free tiers hang)
    images: bool = False  # the model reads a picture sent with the request
    zdr: bool
    # The provider may use what it gets to improve its models or show it to human reviewers
    # (free tiers). Such an endpoint serves synthetic eval data only (settings.py).
    trains: bool = False
    retention_days: NonNegativeInt
    limits: Limits | None = None  # per key; the ops health report measures headroom against it
    checked: date
    source: HttpUrl

    @model_validator(mode="after")
    def _training_is_never_zdr(self) -> Self:
        if self.trains and self.zdr:
            raise ValueError("an endpoint that trains on content cannot be zero-retention")
        return self


class Listener(BaseModel, frozen=True):
    """A speech-to-text endpoint (ADR 0035), billed by the length of the audio."""

    provider: ProviderName
    model: str
    usd_per_hour: Decimal = Field(ge=0)
    min_seconds: NonNegativeInt = 0  # a shorter clip is billed as this long
    timeout_s: PositiveInt
    zdr: bool
    trains: bool = False
    # The founder's decision that lets an endpoint which keeps or trains on what it hears take
    # a person's voice anyway ("A-92"); without one only zdr endpoints that do not train may.
    allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")
    retention_days: NonNegativeInt
    checked: date
    source: HttpUrl

    def cost(self, seconds: float) -> Decimal:
        billed = Decimal(str(max(seconds, self.min_seconds)))
        return self.usd_per_hour * billed / 3600


class Speaker(BaseModel, frozen=True):
    """A text-to-speech endpoint (report 36, step 3), billed by the characters it is given;
    a voice for each way of writing, picked by the sentence's script. Azure is reached by
    `region`; Gemini by `model`, with `style` as the way the voice speaks."""

    provider: Literal["azure", "google"]
    region: str = ""
    model: str = ""
    style: str = ""
    voices: dict[Literal["deva", "latn"], str]
    usd_per_million_chars: Decimal = Field(ge=0)
    timeout_s: PositiveInt
    zdr: bool
    trains: bool = False
    allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")  # as for a listener
    retention_days: NonNegativeInt
    checked: date
    source: HttpUrl

    def cost(self, chars: int) -> Decimal:
        return self.usd_per_million_chars * chars / _MILLION


class TierConfig(BaseModel, frozen=True):
    chain: list[str] = Field(min_length=1)
    # Endpoints on trial, tried ahead of the chain only when `model_trials` is on; the chain
    # behind them takes every step they hand off or fail, so a trial is never load-bearing.
    trial: list[str] = []
    # The founder's decision that lets this tier use endpoints which train on what they get,
    # for this tier only ("A-92": a person's brain dumps and chat captures go to Gemini's free
    # keys). An intimate request takes only zdr endpoints, unless:
    allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")
    # the founder's decision that lets an intimate request of this tier go on, past the zdr
    # endpoints, to the tier's free Gemini keys ("A-108": hard turns had only Groq's Qwen).
    intimate_allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")


class Budget(BaseModel, frozen=True):
    soft_usd: Decimal = Field(gt=0)
    hard_usd: Decimal = Field(gt=0)
    # Tokens per user per UTC day: on free models spend stays 0, and one person must not use
    # up a daily token cap that every user shares.
    soft_tokens: PositiveInt | None = None
    hard_tokens: PositiveInt | None = None

    @model_validator(mode="after")
    def _soft_below_hard(self) -> Self:
        if self.soft_usd > self.hard_usd:
            raise ValueError("soft_usd must not exceed hard_usd")
        if (self.soft_tokens is None) != (self.hard_tokens is None):
            raise ValueError("set both soft_tokens and hard_tokens, or neither")
        if self.soft_tokens and self.hard_tokens and self.soft_tokens > self.hard_tokens:
            raise ValueError("soft_tokens must not exceed hard_tokens")
        return self


class Front(BaseModel, frozen=True):
    """A model that holds the spoken conversation itself (ADR 0038, A-98, A-99): it hears the
    person, decides when they have finished, answers in its own voice, and hands what acts or
    looks deeper to Sakha's brain through one tool. Billed by the tokens it reads and makes."""

    provider: Literal["google"]
    model: str
    voice: str
    usd_per_million_in: Decimal = Field(ge=0)
    usd_per_million_out: Decimal = Field(ge=0)
    timeout_s: PositiveInt
    zdr: bool
    trains: bool = False
    allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")  # as for a listener
    retention_days: NonNegativeInt
    checked: date
    source: HttpUrl

    def cost(self, tokens_in: int, tokens_out: int) -> Decimal:
        return (self.usd_per_million_in * tokens_in + self.usd_per_million_out * tokens_out) / (
            _MILLION
        )


class Searcher(BaseModel, frozen=True):
    """A model that answers from a Google search (A-100): for the news and anything else about
    the world now. What it returns is someone else's words. Billed by the tokens it reads and
    makes; the searches themselves are counted by Google against the key's day."""

    provider: Literal["google"]
    model: str
    usd_per_million_in: Decimal = Field(ge=0)
    usd_per_million_out: Decimal = Field(ge=0)
    timeout_s: PositiveInt
    # Tokens the model may think before it answers; None leaves it to the model. 2.5 Flash
    # thinks by default, and with none a grounded search took 3.5 s at the median instead of
    # 9.0 s (2026-11-05, report 49 section 5.2).
    thinking_budget: NonNegativeInt | None = None
    # How much the model thinks, for models that take a level and refuse a budget. Gemma 4
    # 26B answered 10 of 12 grounded searches with MINIMAL and none of 12 with no thinking
    # setting, every one a 500 or 504 (2026-11-05, report 50 section 4).
    thinking_level: Literal["MINIMAL", "LOW", "MEDIUM", "HIGH"] | None = None
    zdr: bool
    trains: bool = False
    allowed_by: str | None = Field(default=None, pattern=r"^A-\d+$")
    retention_days: NonNegativeInt
    checked: date
    source: HttpUrl

    def cost(self, tokens_in: int, tokens_out: int) -> Decimal:
        return (self.usd_per_million_in * tokens_in + self.usd_per_million_out * tokens_out) / (
            _MILLION
        )


# A budget nothing reaches: every call is still metered and recorded, nothing is refused.
UNCAPPED = Budget(soft_usd=Decimal("1000000"), hard_usd=Decimal("1000000"))


class Registry(BaseModel, frozen=True):
    version: PositiveInt
    budgets: dict[str, Budget]

    def uncapped(self) -> Registry:
        """The same registry with every plan's budget beyond reach (`settings.caps_on`)."""
        return self.model_copy(update={"budgets": dict.fromkeys(self.budgets, UNCAPPED)})

    endpoints: dict[str, Endpoint]
    tiers: dict[Tier, TierConfig]
    # Speech to text, tried in order; only a listener that keeps nothing hears a person.
    listeners: dict[str, Listener] = {}
    # Text to speech, tried in order; only a speaker that keeps nothing says a reply.
    speakers: dict[str, Speaker] = {}
    # The spoken conversation's front, tried in order (A-99).
    fronts: dict[str, Front] = {}
    searchers: dict[str, Searcher] = {}

    @model_validator(mode="after")
    def _complete(self) -> Self:
        if missing := [t for t in TIERS if t not in self.tiers]:
            raise ValueError(f"tiers missing: {missing}")
        for tier, config in self.tiers.items():
            if unknown := [e for e in config.chain + config.trial if e not in self.endpoints]:
                raise ValueError(f"tier {tier} names unknown endpoints: {unknown}")
        # A reader that cannot see would answer from the prompt alone: fields with no page
        # behind them (report 26 section 5.3).
        vision = self.tiers["vision"]
        if blind := [e for e in vision.chain + vision.trial if not self.endpoints[e].images]:
            raise ValueError(f"tier vision names endpoints that read no images: {blind}")
        return self

    def endpoint_for_model(
        self, model_name: str, among: Sequence[str] | None = None
    ) -> tuple[str, Endpoint] | None:
        """Registry entry for a provider-reported model name (exact, or a dated variant),
        looking first at `among` (the chain that ran): free and paid Gemini report one name."""
        if among is not None:
            found = self._match(model_name, [(k, self.endpoints[k]) for k in among])
            if found is not None:
                return found
        return self._match(model_name, list(self.endpoints.items()))

    @staticmethod
    def _match(
        model_name: str, endpoints: list[tuple[str, Endpoint]]
    ) -> tuple[str, Endpoint] | None:
        for key, endpoint in endpoints:
            if re.fullmatch(re.escape(endpoint.model) + _DATED_SUFFIX, model_name) or (
                endpoint.reports_as and re.fullmatch(endpoint.reports_as, model_name)
            ):
                return key, endpoint
        return None


def load_registry(path: Path | None = None) -> Registry:
    """The registry file; defaults to the one shipped with the package."""
    raw = path.read_bytes() if path else files(__package__).joinpath("models.toml").read_bytes()
    return Registry.model_validate(tomllib.loads(raw.decode()))


def cost(price: Price, usage: RequestUsage | RunUsage) -> Decimal:
    """USD for a request or a run; cache reads and writes are billed apart from fresh input."""
    fresh = usage.input_tokens - usage.cache_read_tokens - usage.cache_write_tokens
    total = (
        fresh * price.input
        + usage.cache_read_tokens * price.cache_read
        + usage.cache_write_tokens * price.cache_write
        + usage.output_tokens * price.output
    )
    return total / _MILLION


def prompt_hash(instructions: str, *also: str) -> str:
    """A short name for what a call says to a model: recorded with each model call and with
    each fact version a model wrote, so a change in quality can be tied to a change of prompt
    without keeping any content (ADR 0030). `also` is the rest of what the caller wrote and
    the model reads: the fixed sentences put around the user's message, tool descriptions,
    the output schema. Left out, a change there moved quality under an unchanged name
    (report 30 section 3.7)."""
    return hashlib.sha256("\x1f".join((instructions, *also)).encode()).hexdigest()[:16]


@cache
def schema_words(output: type[BaseModel]) -> str:
    """An output type as the model is shown it, for `prompt_hash`: field names, types and
    descriptions. Worked out once a type: a chat turn asks for its reply's and for each
    tool's arguments, and writing a schema out costs more than the rest of naming a prompt."""
    return json.dumps(output.model_json_schema(), sort_keys=True)
