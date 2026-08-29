"""
Incident Oracle - Configuration

All settings are loaded from environment variables (.env file locally,
real environment variables in production on Railway).
"""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- App ---
    APP_NAME: str = "Incident Oracle"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    PORT: int = 8000

    # --- CORS ---
    # Comma-separated list in .env, e.g.:
    # CORS_ORIGINS=http://localhost:5173,https://incident-oracle.vercel.app
    CORS_ORIGINS_RAW: str = "http://localhost:5173,http://localhost:3000"

    @property
    def CORS_ORIGINS(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS_RAW.split(",")]

    # --- Database ---
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/incident_oracle"

    # --- Redis ---
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 86400  # 24 hours

    # --- LLM Provider ---
    # "mock"      -> free, deterministic dummy responses, zero API calls, zero cost.
    # "anthropic" -> real Claude Sonnet + Opus via the Anthropic API (costs money).
    # Swap this one value (or the env var LLM_PROVIDER) when you're ready to go live.
    LLM_PROVIDER: str = "mock"

    # --- Anthropic / Claude (used only when LLM_PROVIDER=anthropic) ---
    ANTHROPIC_API_KEY: str = ""
    SONNET_MODEL: str = "claude-sonnet-4-5-20250929"
    OPUS_MODEL: str = "claude-opus-4-1-20250805"

    # Estimated $ per 1K tokens, input/output blended, for cost tracking display.
    SONNET_COST_PER_1K_INPUT: float = 0.003
    SONNET_COST_PER_1K_OUTPUT: float = 0.015
    OPUS_COST_PER_1K_INPUT: float = 0.015
    OPUS_COST_PER_1K_OUTPUT: float = 0.075

    # Complexity score (1-10) at/above which we escalate to Opus (the "deep" tier).
    COMPLEXITY_ESCALATION_THRESHOLD: int = 6
    # Confidence score (0-100) below which we'd flag for human review.
    CONFIDENCE_ESCALATION_THRESHOLD: int = 70

    # --- Security ---
    API_KEY_HEADER: str = "X-API-Key"
    API_SECRET_KEY: str = "change-me-in-production"

    # --- Logging ---
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance - avoids re-reading .env on every import."""
    return Settings()


settings = get_settings()
