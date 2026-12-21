from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables prefixed with GRIDWISE_."""

    model_config = SettingsConfigDict(env_prefix="GRIDWISE_", env_file=".env", extra="ignore")

    app_name: str = "GridWise"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
