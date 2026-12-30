"""Environment-backed BLACK NEXUS platform settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. PostgreSQL is mandatory for platform state."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = Field(default="", validation_alias="DATABASE_URL")
    app_name: str = "BLACK NEXUS Core Platform"
    environment: str = Field(default="development", validation_alias="APP_ENV")
    dev_auth_enabled: bool = Field(default=False, validation_alias="DEV_AUTH_ENABLED")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.database_url:
        raise ValueError("DATABASE_URL is required; PostgreSQL is mandatory.")
    return settings
