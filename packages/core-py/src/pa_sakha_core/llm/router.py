from collections.abc import Callable

from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.models.typesafe import TypeSafeModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.typesafe import TypeSafeProvider
from pydantic_ai.settings import ModelSettings

from pa_sakha_core.llm.keys import KeyPool, RotatingModel
from pa_sakha_core.llm.registry import Endpoint, ProviderName, Registry, Tier
from pa_sakha_core.settings import Settings

# Groq and Mistral speak the OpenAI chat API, so they need no SDK of their own.
BASE_URLS: dict[ProviderName, str] = {
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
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
    }[provider]
    keys = [k.get_secret_value() for k in ([single] if single else []) + many]
    return list(dict.fromkeys(keys))


def provider_builder(settings: Settings) -> ModelBuilder:
    """Builds real provider models; API keys come from settings, never from code. An endpoint
    with several keys gets a RotatingModel over one pool that every build shares."""
    pools: dict[str, KeyPool] = {}

    def one(endpoint: Endpoint, key: str) -> Model:
        name = endpoint.model
        settings = ModelSettings(timeout=endpoint.timeout_s) if endpoint.timeout_s else None
        match endpoint.provider:
            case "anthropic":
                return AnthropicModel(
                    name, provider=AnthropicProvider(api_key=key), settings=settings
                )
            case "openai":
                return OpenAIResponsesModel(
                    name, provider=OpenAIProvider(api_key=key), settings=settings
                )
            case "google":
                return GoogleModel(name, provider=GoogleProvider(api_key=key), settings=settings)
            case "deepseek":
                return OpenAIChatModel(
                    name, provider=DeepSeekProvider(api_key=key), settings=settings
                )
            case "typesafe":
                provider = TypeSafeProvider(api_key=key)
                return TypeSafeModel(name, provider=provider, settings=settings)
            case "groq" | "mistral":
                provider = OpenAIProvider(base_url=BASE_URLS[endpoint.provider], api_key=key)
                return OpenAIChatModel(name, provider=provider, settings=settings)

    def build(endpoint: Endpoint) -> Model:
        keys = api_keys(settings, endpoint.provider)
        if not keys:
            names = {
                "google": "PA_SAKHA_GEMINI_API_KEY or PA_SAKHA_GEMINI_API_KEYS",
                "groq": "PA_SAKHA_GROQ_API_KEYS",
                "mistral": "PA_SAKHA_MISTRAL_API_KEYS",
            }.get(endpoint.provider, f"PA_SAKHA_{endpoint.provider.upper()}_API_KEY")
            raise MissingApiKeyError(f"{names} is not set")
        if len(keys) == 1:
            return one(endpoint, keys[0])
        pool = pools.setdefault(f"{endpoint.provider}:{endpoint.model}", KeyPool(len(keys)))
        return RotatingModel([one(endpoint, k) for k in keys], pool)

    return build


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

    def model(self, tier: Tier, *, intimate: bool) -> Model:
        models = [
            self._build(self.registry.endpoints[name])
            for name in self.chain(tier, intimate=intimate)
        ]
        return models[0] if len(models) == 1 else FallbackModel(*models)
