from collections.abc import Callable

from pydantic import SecretStr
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

from pa_sakha_core.llm.registry import Endpoint, Registry, Tier
from pa_sakha_core.settings import Settings


class MissingApiKeyError(RuntimeError):
    pass


class NoZdrRouteError(RuntimeError):
    """An intimate turn has no zero-data-retention endpoint in its tier; fail closed."""


type ModelBuilder = Callable[[Endpoint], Model]


def provider_builder(settings: Settings) -> ModelBuilder:
    """Builds real provider models; API keys come from settings, never from code."""

    def key(name: str, value: SecretStr | None) -> str:
        if value is None:
            raise MissingApiKeyError(f"PA_SAKHA_{name.upper()}_API_KEY is not set")
        return value.get_secret_value()

    def build(endpoint: Endpoint) -> Model:
        match endpoint.provider:
            case "anthropic":
                provider = AnthropicProvider(api_key=key("anthropic", settings.anthropic_api_key))
                return AnthropicModel(endpoint.model, provider=provider)
            case "openai":
                provider = OpenAIProvider(api_key=key("openai", settings.openai_api_key))
                return OpenAIResponsesModel(endpoint.model, provider=provider)
            case "google":
                provider = GoogleProvider(api_key=key("gemini", settings.gemini_api_key))
                return GoogleModel(endpoint.model, provider=provider)
            case "deepseek":
                provider = DeepSeekProvider(api_key=key("deepseek", settings.deepseek_api_key))
                return OpenAIChatModel(endpoint.model, provider=provider)
            case "typesafe":
                provider = TypeSafeProvider(api_key=key("typesafe", settings.typesafe_api_key))
                return TypeSafeModel(endpoint.model, provider=provider)

    return build


class Router:
    """Turns a tier into a model with fallbacks; intimate turns see only ZDR endpoints."""

    def __init__(self, registry: Registry, settings: Settings, build: ModelBuilder) -> None:
        self.registry = registry
        self._build = build
        self._trials = settings.model_trials
        self._allow_non_zdr = settings.allow_non_zdr_intimate and settings.environment in (
            "local",
            "test",
        )

    def chain(self, tier: Tier, *, intimate: bool) -> list[str]:
        config = self.registry.tiers[tier]
        chain = [*config.trial, *config.chain] if self._trials else config.chain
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
