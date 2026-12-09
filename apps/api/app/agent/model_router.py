"""Pick the chat model for a run: the configured primary model with ordered fallbacks,
all served through OpenRouter's OpenAI-compatible API."""

from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openrouter import OpenRouterProvider

from app.config import Settings, get_settings


class ModelRouter:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._provider: OpenRouterProvider | None = None

    @property
    def provider(self) -> OpenRouterProvider:
        if self._provider is None:
            key = self._settings.openrouter_api_key
            if key is None:
                raise RuntimeError("OPENROUTER_API_KEY is not set")
            self._provider = OpenRouterProvider(api_key=key.get_secret_value())
        return self._provider

    def chat_model(self, name: str) -> Model:
        return OpenAIChatModel(name, provider=self.provider)

    def model_for(self, primary: str | None = None, fallbacks: list[str] | None = None) -> Model:
        """Primary model, wrapped in a FallbackModel when fallbacks are configured."""
        primary = primary or self._settings.default_primary_model
        fallbacks = fallbacks if fallbacks is not None else self._settings.default_fallback_models
        names = [primary, *[f for f in fallbacks if f != primary]]
        models = [self.chat_model(n) for n in names]
        if len(models) == 1:
            return models[0]
        return FallbackModel(models[0], *models[1:])
