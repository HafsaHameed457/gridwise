from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables prefixed with GRIDWISE_."""

    model_config = SettingsConfigDict(env_prefix="GRIDWISE_", env_file=".env", extra="ignore")

    app_name: str = "GridWise"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://gridwise:gridwise@localhost:5432/gridwise"
    api_key: str | None = None
    eia_api_key: str | None = None
    embedding_provider: str = "hash"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    ingest_interval_hours: int = 24


@lru_cache
def get_settings() -> Settings:
    return Settings()
