"""Environment-backed application settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. DATABASE_URL is mandatory for database operations."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = Field(default="", validation_alias="DATABASE_URL")
    app_name: str = "Nexus Dossier Engine API"
    environment: str = Field(default="development", validation_alias="APP_ENV")
    dev_auth_enabled: bool = Field(default=False, validation_alias="DEV_AUTH_ENABLED")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings and fail clearly when PostgreSQL is not configured."""
    settings = Settings()
    if not settings.database_url:
        raise ValueError("DATABASE_URL is required; PostgreSQL is mandatory.")
    return settings
