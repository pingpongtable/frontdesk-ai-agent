from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# USD per million tokens (input, output). Used to price usage_events; unknown models cost 0.
DEFAULT_MODEL_PRICES: dict[str, tuple[float, float]] = {
    "anthropic/claude-haiku-5.5": (0.1, 0.5),
    "anthropic/claude-haiku-4.5": (1.0, 5.0),
    "anthropic/claude-3.5-haiku": (0.8, 4.0),
    "openai/gpt-4o-mini": (0.15, 0.6),
    "google/gemini-2.5-flash-lite": (0.1, 0.4),
    "typesafe/jev-1.13": (0.042, 0.0),
    "openai/text-embedding-3-small": (0.02, 0.0),
}


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables and `.env`."""

    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    app_env: str = "development"
    app_name: str = "Interactive AI Agent"

    database_url: str = "postgresql+asyncpg://agent:agent@localhost:5432/agent"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: SecretStr = SecretStr("change-me")
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 60 * 12
    widget_token_days: int = 30

    # "live" calls OpenRouter. "offline" uses deterministic local stand-ins for every model
    # (chat, triage, grounding, embeddings): for tests, CI seeding and development without a key.
    model_mode: Literal["live", "offline"] = "live"
    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    default_primary_model: str = "anthropic/claude-haiku-5.5"
    default_fallback_models: list[str] = Field(
        default_factory=lambda: ["openai/gpt-4o-mini", "google/gemini-2.5-flash-lite"]
    )
    model_timeout_seconds: float = 30.0
    # Structured classifier (triage + grounding). Jev first, then a small general LLM.
    triage_model: str = "typesafe/jev-1.13"
    triage_decisions_url: str = "https://openrouter.ai/api/alpha/decisions"
    triage_fallback_model: str = "openai/gpt-4o-mini"
    triage_timeout_seconds: float = 10.0
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimensions: int = 1536
    # Embeddings use any OpenAI-compatible endpoint; defaults to OpenRouter.
    embedding_base_url: str | None = None
    embedding_api_key: SecretStr | None = None
    model_prices: dict[str, tuple[float, float]] = Field(
        default_factory=lambda: dict(DEFAULT_MODEL_PRICES)
    )

    vision_model: str = "anthropic/claude-haiku-5.5"
    upload_dir: str = "./data/uploads"

    hold_minutes: int = 10
    kb_top_k: int = 5
    kb_chunk_chars: int = 1200
    history_messages: int = 12

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:5174"]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
