"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for HEVIKA AI Desktop Assistant."""

    # Product Metadata
    PROJECT_NAME: str = "HEVIKA AI"
    APP_NAME: str = "HEVIKA Desktop"
    TAGLINE: str = "Your Intelligence. Your Control."
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/api/v1"
    PLATFORM: str = "Windows 10/11"

    # Server Configuration
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # CORS Policy (restricted to local development frontend)
    ALLOWED_ORIGINS: List[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/hevika.log"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
