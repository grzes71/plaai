"""Runtime settings read from environment variables (.env)."""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class AIEndpoint:
    """Connection settings for one model behind an OpenAI-compatible API."""

    provider: str
    api_key: str = field(repr=False)
    base_url: str
    model: str

    @property
    def is_configured(self) -> bool:
        return bool(self.provider and self.api_key and self.model)

    @property
    def price_key(self) -> str:
        """Key of this model in config/analysis.yaml `pricing`."""
        return f"{self.provider}/{self.model}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://plaai:plaai_dev@localhost:5432/plaai"

    # AI provider: any API compatible with the OpenAI Chat Completions API (ADR-0006).
    ai_provider: str = ""  # label used in logs and cost records, e.g. openai, deepseek, gemini
    ai_api_key: str = ""
    ai_base_url: str = ""  # empty = the official OpenAI endpoint
    ai_model: str = ""
    ai_reviewer_model: str = ""  # optional stronger model for the Legal Reviewer
    # Embeddings may need a different provider (e.g. DeepSeek has no embeddings API).
    # Empty values fall back to the AI_* settings above.
    ai_embedding_provider: str = ""
    ai_embedding_api_key: str = ""
    ai_embedding_base_url: str = ""
    ai_embedding_model: str = ""
    session_secret: str = Field(default="", min_length=0)
    session_max_age_seconds: int = 7 * 24 * 3600
    public_hostname: str = "localhost"
    config_dir: Path = Path(__file__).resolve().parents[3] / "config"

    login_max_attempts: int = 5
    login_window_seconds: int = 15 * 60

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def chat_model(self) -> "AIEndpoint":
        return AIEndpoint(self.ai_provider, self.ai_api_key, self.ai_base_url, self.ai_model)

    @property
    def reviewer_model(self) -> "AIEndpoint":
        return AIEndpoint(
            self.ai_provider,
            self.ai_api_key,
            self.ai_base_url,
            self.ai_reviewer_model or self.ai_model,
        )

    @property
    def embedding_model(self) -> "AIEndpoint":
        return AIEndpoint(
            self.ai_embedding_provider or self.ai_provider,
            self.ai_embedding_api_key or self.ai_api_key,
            self.ai_embedding_base_url or self.ai_base_url,
            self.ai_embedding_model,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
