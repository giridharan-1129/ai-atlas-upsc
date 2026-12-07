"""Typed application configuration.

Every tunable value in the system is declared here and validated at startup.
Nothing reads `os.environ` directly anywhere else in the codebase -- that is
what makes limits auditable and keeps secrets out of ad-hoc call sites.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- application ------------------------------------------------------
    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    # --- database ---------------------------------------------------------
    database_url: str = (
        "postgresql+asyncpg://geo_atlas:geo_atlas_dev_password@localhost:5432/geo_atlas"
    )
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=5, ge=0, le=100)
    db_pool_timeout_seconds: int = Field(default=10, ge=1, le=120)
    db_statement_timeout_ms: int = Field(default=8000, ge=100, le=60_000)
    db_echo: bool = False

    # --- cors -------------------------------------------------------------
    # NoDecode: stop pydantic-settings JSON-decoding this before our validator
    # runs, so a plain comma-separated .env value is accepted.
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # --- basemap (public values, returned by GET /api/v1/map/config) ------
    map_style_url: str = "https://tiles.openfreemap.org/styles/liberty"
    map_attribution: str = "© OpenFreeMap contributors © OpenStreetMap contributors"
    map_default_center_lng: float = 78.9629
    map_default_center_lat: float = 22.5937
    map_default_zoom: float = 3.6
    map_min_zoom: float = 1.5
    map_max_zoom: float = 16.0

    # --- request / response limits ---------------------------------------
    chat_message_max_chars: int = Field(default=2000, ge=16, le=8000)
    chat_context_entity_max: int = Field(default=8, ge=0, le=50)
    search_page_size_max: int = Field(default=50, ge=1, le=200)
    map_features_max_count: int = Field(default=500, ge=1, le=5000)
    map_features_max_bbox_area_sq_deg: float = Field(default=2500.0, gt=0)
    map_action_max_entities: int = Field(default=200, ge=1, le=1000)

    # --- rate limiting ----------------------------------------------------
    rate_limit_enabled: bool = True
    rate_limit_chat_per_minute: int = Field(default=30, ge=1)
    rate_limit_read_per_minute: int = Field(default=240, ge=1)

    # --- ai ---------------------------------------------------------------
    ai_enabled: bool = False
    ai_provider: Literal["openai", "none"] = "openai"
    openai_api_key: str = ""
    ai_intent_model: str = "gpt-4o-mini"
    ai_answer_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = Field(default=12.0, gt=0, le=120)
    ai_max_output_tokens: int = Field(default=400, ge=32, le=4000)
    ai_max_concurrency: int = Field(default=4, ge=1, le=64)

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string from .env as well as a real list."""
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def ai_available(self) -> bool:
        """AI is only usable when explicitly enabled *and* credentialed.

        A missing key must degrade to the deterministic engine, never raise
        at request time (spec 1.3 principle 6: graceful degradation).
        """
        return self.ai_enabled and self.ai_provider == "openai" and bool(self.openai_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
