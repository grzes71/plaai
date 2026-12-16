"""Runtime settings read from environment variables (.env)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://plaai:plaai_dev@localhost:5432/plaai"
    openai_api_key: str = ""
    session_secret: str = Field(default="", min_length=0)
    session_max_age_seconds: int = 7 * 24 * 3600
    public_hostname: str = "localhost"
    config_dir: Path = Path(__file__).resolve().parents[3] / "config"

    login_max_attempts: int = 5
    login_window_seconds: int = 15 * 60

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
