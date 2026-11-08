import json
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, cast

import httpx2
from openai import AsyncOpenAI
from pydantic_ai import RunContext
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelMessage, ModelResponse, ModelResponseStreamEvent
from pydantic_ai.models import (
    CompletedStreamedResponse,
    Model,
    ModelRequestParameters,
    StreamedResponse,
)
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from pa_sakha_core.llm import provenance
from pa_sakha_core.llm.keys import KeyPool, RotatingModel
from pa_sakha_core.llm.registry import Endpoint, ProviderName, Registry, Tier
from pa_sakha_core.settings import Settings

# Groq, Mistral, Cerebras and NVIDIA's API catalog speak the OpenAI chat API, so they need no
# SDK of their own.
BASE_URLS: dict[ProviderName, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
}


class MissingApiKeyError(RuntimeError):
    pass


class TrainingOnlyError(MissingApiKeyError):
    """Every endpoint left in the tier trains on what it gets, and this process may not use
    them (settings.allow_training_endpoints); held like a missing key."""


class NoZdrRouteError(RuntimeError):
    """An intimate turn has no zero-data-retention endpoint in its tier; fail closed."""


type ModelBuilder = Callable[[Endpoint], Model]


def api_keys(settings: Settings, provider: ProviderName) -> list[str]:
    """Every key configured for a provider, in order, without repeats."""
    single, many = {
        "anthropic": (settings.anthropic_api_key, []),
        "openai": (settings.openai_api_key, []),
        "google": (settings.gemini_api_key, settings.gemini_api_keys),
        "deepseek": (settings.deepseek_api_key, settings.deepseek_api_keys),
        "typesafe": (settings.typesafe_api_key, []),
        "groq": (None, settings.groq_api_keys),
        "mistral": (None, settings.mistral_api_keys),
        "cerebras": (None, settings.cerebras_api_keys),
        "nvidia": (None, settings.nvidia_api_keys),
        "google_paid": (None, settings.gemini_paid_api_keys),
    }[provider]
    keys = [k.get_secret_value() for k in ([single] if single else []) + many]
    return list(dict.fromkeys(keys))


# A provider's SDK retries a failed request by itself (twice by default, with backoff), which
# hides the failure from this module: an endpoint that hangs is asked three times before the
# chain moves on, and a 429 is retried on the same key before the pool can rest it. Failing
# over is this module's job, so the SDKs retry nothing.
SDK_RETRIES = 0
# The read timeout for an endpoint whose registry entry names none (the library's default),
# and how long an idle connection is kept for the next request.
BACKSTOP_TIMEOUT_S = 600.0
KEEP_ALIVE_S = 60.0


def provider_builder(settings: Settings) -> ModelBuilder:
    """Builds real provider models; API keys come from settings, never from code. Each endpoint
    is a RotatingModel over its keys, with one pool that every build shares.

    What is costly is made once and kept for the life of the process: one HTTP client for
    every provider, so a turn finds the connection the last one left open, and one SDK client
    per key. A provider's SDK is imported when its first endpoint is built, so a process
    carries only the SDKs of the providers it has keys for."""
    pools: dict[str, KeyPool] = {}
    providers: dict[tuple[ProviderName, str], Any] = {}
    shared: list[httpx2.AsyncClient] = []

    def http() -> httpx2.AsyncClient:
        if not shared:
            shared.append(
                httpx2.AsyncClient(
                    timeout=httpx2.Timeout(BACKSTOP_TIMEOUT_S, connect=5.0),
                    limits=httpx2.Limits(
                        max_connections=100,
                        max_keepalive_connections=20,
                        keepalive_expiry=KEEP_ALIVE_S,
                    ),
                )
            )
        return shared[0]

    def openai_client(key: str, base_url: str | None = None) -> AsyncOpenAI:
        return AsyncOpenAI(
            api_key=key, base_url=base_url, max_retries=SDK_RETRIES, http_client=http()
        )

    def kept[P](endpoint: Endpoint, key: str, make: Callable[[], P]) -> P:
        if (endpoint.provider, key) not in providers:
            providers[endpoint.provider, key] = make()
        return cast(P, providers[endpoint.provider, key])

    def one(endpoint: Endpoint, key: str) -> Model:
        name = endpoint.model
        settings = ModelSettings(timeout=endpoint.timeout_s) if endpoint.timeout_s else None
        match endpoint.provider:
            case "anthropic":
                from anthropic import AsyncAnthropic
                from pydantic_ai.models.anthropic import AnthropicModel
                from pydantic_ai.providers.anthropic import AnthropicProvider

                def anthropic() -> AnthropicProvider:
                    client = AsyncAnthropic(
                        api_key=key, max_retries=SDK_RETRIES, http_client=http()
                    )
                    return AnthropicProvider(anthropic_client=client)

                made = kept(endpoint, key, anthropic)
                return AnthropicModel(name, provider=made, settings=settings)
            case "google" | "google_paid":
                from pydantic_ai.models.google import GoogleModel
                from pydantic_ai.providers.google import GoogleProvider

                # Google's SDK retries only when given retry options.
                made = kept(endpoint, key, lambda: GoogleProvider(api_key=key, http_client=http()))
                return GoogleModel(name, provider=made, settings=settings)
            case "typesafe":
                from pydantic_ai.models.typesafe import TypeSafeModel
                from pydantic_ai.providers.typesafe import TypeSafeProvider
                from typesafe_sdk import AsyncTypeSafeClient, RetryPolicy

                def typesafe() -> TypeSafeProvider:
                    client = AsyncTypeSafeClient(
                        api_key=key, retry=RetryPolicy(max_retries=SDK_RETRIES), http_client=http()
                    )
                    return TypeSafeProvider(typesafe_client=client)

                return TypeSafeModel(
                    name, provider=kept(endpoint, key, typesafe), settings=settings
                )
            case "deepseek":
                from pydantic_ai.providers.deepseek import DeepSeekProvider

                made = kept(
                    endpoint,
                    key,
                    lambda: DeepSeekProvider(
                        openai_client=openai_client(key, "https://api.deepseek.com")
                    ),
                )
                # Thinking is on by default and refuses a forced tool call, which is how a
                # typed answer is asked for (400 on 2026-10-14).
                quiet = ModelSettings(extra_body={"thinking": {"type": "disabled"}})
                return OpenAIChatModel(name, provider=made, settings={**(settings or {}), **quiet})
            case "openai":
                made = kept(endpoint, key, lambda: OpenAIProvider(openai_client=openai_client(key)))
                return OpenAIResponsesModel(name, provider=made, settings=settings)
            case "groq" | "mistral" | "cerebras" | "nvidia":
                url = BASE_URLS[endpoint.provider]
                made = kept(
                    endpoint, key, lambda: OpenAIProvider(openai_client=openai_client(key, url))
                )
                return OpenAIChatModel(name, provider=made, settings=settings)

    def build(endpoint: Endpoint) -> Model:
        keys = api_keys(settings, endpoint.provider)
        if not keys:
            names = {
                "google": "PA_SAKHA_GEMINI_API_KEY or PA_SAKHA_GEMINI_API_KEYS",
                "deepseek": "PA_SAKHA_DEEPSEEK_API_KEY or PA_SAKHA_DEEPSEEK_API_KEYS",
                "groq": "PA_SAKHA_GROQ_API_KEYS",
                "mistral": "PA_SAKHA_MISTRAL_API_KEYS",
                "cerebras": "PA_SAKHA_CEREBRAS_API_KEYS",
                "nvidia": "PA_SAKHA_NVIDIA_API_KEYS",
                "google_paid": "PA_SAKHA_GEMINI_PAID_API_KEYS",
            }.get(endpoint.provider, f"PA_SAKHA_{endpoint.provider.upper()}_API_KEY")
            raise MissingApiKeyError(f"{names} is not set")
        new = KeyPool(len(keys), wait_s=settings.model_key_wait_s, pace_s=settings.model_key_pace_s)
        pool = pools.setdefault(f"{endpoint.provider}:{endpoint.model}", new)
        label = f"{endpoint.provider}:{endpoint.model}"
        return RotatingModel([one(endpoint, k) for k in keys], pool, label)

    return build


log = logging.getLogger(__name__)


class Mended:
    """A stream that, when it breaks while it is read, is replaced by the answer to the same
    request made again without streaming. What was already passed on is followed by the whole
    of the new answer from its start, and a listener withdraws what it showed."""

    def __init__(
        self, stream: StreamedResponse, again: Callable[[], Awaitable[StreamedResponse]]
    ) -> None:
        self._stream, self._again = stream, again
        self._events: AsyncIterator[ModelResponseStreamEvent] | None = None

    def __aiter__(self) -> AsyncIterator[ModelResponseStreamEvent]:
        if self._events is None:
            self._events = self._read()
        return self._events

    async def _read(self) -> AsyncIterator[ModelResponseStreamEvent]:
        try:
            async for event in self._stream:
                yield event
            return
        except Exception as exc:
            if self._stream.cancelled:
                raise
            log.warning("a stream broke while it was read: %s", type(exc).__name__)
        self._stream = await self._again()
        async for event in self._stream:
            yield event

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)


class Steady(WrapperModel):
    """A chain whose streamed request survives a stream that breaks after it has opened. A
    chain moves to its next endpoint only while a stream is being opened; an error that
    arrives later (a provider that reports a failed tool call at the end of its stream)
    would end the turn. Here the request is made again without streaming, which has the
    chain's whole failover, and its answer is passed on as the rest of the stream."""

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        async def again() -> StreamedResponse:
            whole = await self.wrapped.request(messages, model_settings, model_request_parameters)
            return CompletedStreamedResponse(
                whole, model_request_parameters=model_request_parameters, replay_events=True
            )

        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield cast(StreamedResponse, Mended(stream, again))


class ProviderDataRefusedError(ModelAPIError):
    """An endpoint that trains was asked to serve a run holding a provider's API data; the
    chain goes on to the next endpoint (`llm.provenance`)."""


class NotOnProviderData(WrapperModel):
    """An endpoint that trains on what it gets, refusing every request of a run that holds a
    provider's API data (report 47 section 1), before anything is sent."""

    def _refuse(self) -> None:
        if held := provenance.held():
            raise ProviderDataRefusedError(
                self.model_name, f"trains on content; the run holds {held[0]} data"
            )

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        self._refuse()
        return await super().request(messages, model_settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        self._refuse()
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield stream


class TooLargeError(ModelAPIError):
    """A request larger than the endpoint takes in a minute; the chain goes on to the next."""


# Characters a token holds, counted low (English runs about four; Devanagari fewer), so a
# request is passed over only when even the low count is past the endpoint's minute.
CHARS_A_TOKEN = 4


def request_chars(
    messages: list[ModelMessage], model_request_parameters: ModelRequestParameters
) -> int:
    """About what a request sends: the words of its messages and instructions, tool calls'
    arguments, and the tools' names, descriptions and schemas."""
    total = 0
    for message in messages:
        total += len(getattr(message, "instructions", None) or "")
        for part in message.parts:
            content = getattr(part, "content", None)
            if isinstance(content, str):
                total += len(content)
            elif content is not None:
                total += len(json.dumps(content, default=str))
            args = getattr(part, "args", None)
            if args is not None:
                total += len(args if isinstance(args, str) else json.dumps(args, default=str))
    for tool in (*model_request_parameters.function_tools, *model_request_parameters.output_tools):
        total += len(tool.name) + len(tool.description or "")
        total += len(json.dumps(tool.parameters_json_schema))
    return total


class WithinItsMinute(WrapperModel):
    """An endpoint whose tokens a minute (`limits.tpm`) are fewer than a request holds: Groq's
    free models take 8,000, less than one long chat turn, and answered such a request 429 in
    100 ms, which rested the keys a short turn could have used (2026-11-08). Passed over before
    anything is sent."""

    def __init__(self, wrapped: Model, tpm: int) -> None:
        super().__init__(wrapped)
        self.tpm = tpm

    def _refuse(self, messages: list[ModelMessage], params: ModelRequestParameters) -> None:
        tokens = request_chars(messages, params) // CHARS_A_TOKEN
        if tokens > self.tpm:
            log.info(
                "%s passed over: about %d tokens, %d a minute", self.model_name, tokens, self.tpm
            )
            raise TooLargeError(self.model_name, f"about {tokens} tokens, {self.tpm} a minute")

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        self._refuse(messages, model_request_parameters)
        return await super().request(messages, model_settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        self._refuse(messages, model_request_parameters)
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield stream


class Quickest(FallbackModel):
    """A chain that, for each request, puts its endpoints that have lately answered slowly
    (`KeyPool.slow`) behind the others, keeping each group in the registry's order."""

    def __init__(self, *models: Model) -> None:
        super().__init__(*models)
        self._order = list(self.models)

    def _quickest(self) -> list[Model]:
        quick = [m for m in self._order if not _slow(m)]
        return (
            quick + [m for m in self._order if _slow(m)]
            if len(quick) < len(self._order)
            else self._order
        )

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        self.models = self._quickest()  # a request already running keeps the list it began
        return await super().request(messages, model_settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        self.models = self._quickest()
        async with super().request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as stream:
            yield stream


def _slow(model: Model) -> bool:
    while not isinstance(model, RotatingModel) and isinstance(model, WrapperModel):
        model = model.wrapped
    return isinstance(model, RotatingModel) and model.pool.slow()


class Router:
    """Turns a tier into a model with fallbacks; intimate turns see only ZDR endpoints."""

    def __init__(self, registry: Registry, settings: Settings, build: ModelBuilder) -> None:
        self.registry = registry
        self._build = build
        self._trials = settings.model_trials
        relaxed = settings.environment in ("local", "test")
        self._allow_non_zdr = settings.allow_non_zdr_intimate and relaxed
        self._allow_training = settings.allow_training_endpoints and relaxed

    def chain(self, tier: Tier, *, intimate: bool) -> list[str]:
        config = self.registry.tiers[tier]
        chain = [*config.trial, *config.chain] if self._trials else config.chain
        if not self._allow_training:
            # A founder's decision (`allowed_by`, A-92 and A-97) lets in Gemini's free keys and
            # no other endpoint that trains: it named Google, whatever else the chain holds.
            chain = [
                name
                for name in chain
                if not (endpoint := self.registry.endpoints[name]).trains
                or (config.allowed_by is not None and endpoint.provider == "google")
            ]
            if not chain:
                raise TrainingOnlyError(f"every endpoint of tier {tier} trains on content")
        else:
            # Only synthetic evals get here: a billed endpoint is their overflow, after every
            # free one (A-71), in its own order. sorted() is stable.
            chain = sorted(chain, key=lambda name: self.registry.endpoints[name].price.input > 0)
        if intimate and not self._allow_non_zdr:
            # Zero retention first; then, where the founder decided it (A-108), the tier's free
            # Gemini keys, which the training filter above let in only under `allowed_by`.
            endpoints = self.registry.endpoints
            kept = [name for name in chain if endpoints[name].zdr]
            if config.intimate_allowed_by is not None:
                kept += [
                    name
                    for name in chain
                    if not endpoints[name].zdr and endpoints[name].provider == "google"
                ]
            chain = kept
            if not chain:
                raise NoZdrRouteError(f"tier {tier} has no ZDR endpoint for an intimate turn")
        return list(chain)

    def model(self, tier: Tier, *, intimate: bool) -> Model:
        """The tier's chain as one model; an endpoint without keys is left out, so adding a
        provider to a chain never breaks a deployment that has no key for it yet."""
        models: list[Model] = []
        missing: MissingApiKeyError | None = None
        for name in self.chain(tier, intimate=intimate):
            endpoint = self.registry.endpoints[name]
            try:
                built = self._build(endpoint)
            except MissingApiKeyError as exc:
                missing = exc
                continue
            if endpoint.limits is not None and endpoint.limits.tpm is not None:
                built = WithinItsMinute(built, endpoint.limits.tpm)
            models.append(NotOnProviderData(built) if endpoint.trains else built)
        if not models:
            raise missing or MissingApiKeyError(f"tier {tier} has no endpoint")
        return Steady(models[0] if len(models) == 1 else Quickest(*models))
