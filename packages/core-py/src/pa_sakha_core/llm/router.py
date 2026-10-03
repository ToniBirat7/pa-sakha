from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from typing import Any, cast

import httpx2
from openai import AsyncOpenAI
from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.profiles import ModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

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
        "deepseek": (settings.deepseek_api_key, []),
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
                return OpenAIChatModel(name, provider=made, settings=settings)
            case "openai":
                made = kept(endpoint, key, lambda: OpenAIProvider(openai_client=openai_client(key)))
                return OpenAIResponsesModel(name, provider=made, settings=settings)
            case "groq" | "mistral" | "cerebras" | "nvidia":
                url = BASE_URLS[endpoint.provider]
                made = kept(
                    endpoint, key, lambda: OpenAIProvider(openai_client=openai_client(key, url))
                )
                # Groq refuses JSON mode beside tools ("json mode cannot be combined with
                # tool/function calling"), so a reply asked for as text is asked for by
                # instructions alone.
                profile = (
                    ModelProfile(supports_json_object_output=False)
                    if endpoint.provider == "groq"
                    else None
                )
                return OpenAIChatModel(name, provider=made, profile=profile, settings=settings)

    def build(endpoint: Endpoint) -> Model:
        keys = api_keys(settings, endpoint.provider)
        if not keys:
            names = {
                "google": "PA_SAKHA_GEMINI_API_KEY or PA_SAKHA_GEMINI_API_KEYS",
                "groq": "PA_SAKHA_GROQ_API_KEYS",
                "mistral": "PA_SAKHA_MISTRAL_API_KEYS",
                "cerebras": "PA_SAKHA_CEREBRAS_API_KEYS",
                "nvidia": "PA_SAKHA_NVIDIA_API_KEYS",
                "google_paid": "PA_SAKHA_GEMINI_PAID_API_KEYS",
            }.get(endpoint.provider, f"PA_SAKHA_{endpoint.provider.upper()}_API_KEY")
            raise MissingApiKeyError(f"{names} is not set")
        new = KeyPool(len(keys), wait_s=settings.model_key_wait_s)
        pool = pools.setdefault(f"{endpoint.provider}:{endpoint.model}", new)
        label = f"{endpoint.provider}:{endpoint.model}"
        return RotatingModel([one(endpoint, k) for k in keys], pool, label)

    return build


class Written(WrapperModel):
    """Asks the model it wraps for a structured reply as text it writes in its message, not as
    an output tool call, when the agent leaves the way open. The text arrives in pieces on
    endpoints where a tool call arrives whole (`Endpoint.streams_text`)."""

    def prepare_request(
        self, model_settings: ModelSettings | None, model_request_parameters: ModelRequestParameters
    ) -> tuple[ModelSettings | None, ModelRequestParameters]:
        asked = model_request_parameters.with_default_output_mode("prompted")
        return super().prepare_request(model_settings, asked)

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        asked = model_request_parameters.with_default_output_mode("prompted")
        return await super().request(messages, model_settings, asked)

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        asked = model_request_parameters.with_default_output_mode("prompted")
        async with super().request_stream(messages, model_settings, asked, run_context) as stream:
            yield stream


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
            chain = [name for name in chain if not self.registry.endpoints[name].trains]
            if not chain:
                raise TrainingOnlyError(f"every endpoint of tier {tier} trains on content")
        if intimate and not self._allow_non_zdr:
            chain = [name for name in chain if self.registry.endpoints[name].zdr]
            if not chain:
                raise NoZdrRouteError(f"tier {tier} has no ZDR endpoint for an intimate turn")
        return list(chain)

    def model(self, tier: Tier, *, intimate: bool, streamed: bool = False) -> Model:
        """The tier's chain as one model; an endpoint without keys is left out, so adding a
        provider to a chain never breaks a deployment that has no key for it yet. For a
        `streamed` run, an endpoint that streams written text is asked for its reply that
        way; each endpoint of the chain is asked in its own way."""
        models: list[Model] = []
        missing: MissingApiKeyError | None = None
        for name in self.chain(tier, intimate=intimate):
            try:
                endpoint = self.registry.endpoints[name]
                model = self._build(endpoint)
                models.append(Written(model) if streamed and endpoint.streams_text else model)
            except MissingApiKeyError as exc:
                missing = exc
        if not models:
            raise missing or MissingApiKeyError(f"tier {tier} has no endpoint")
        return models[0] if len(models) == 1 else FallbackModel(*models)
