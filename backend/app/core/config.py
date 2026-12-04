# FILE:                  backend/app/core/config.py
# PURPOSE:               Strongly typed application settings loaded from environment variables and `.env` via `pydantic-settings`.
# FEATURES:              Platform configuration across F1-F26
# TECH:                  `pydantic-settings` (`BaseSettings`, `SettingsConfigDict`), `functools.lru_cache`.
# CONTENTS TO IMPLEMENT:
#   - `Settings(BaseSettings)`:
#     * Database: `DATABASE_URL: str`
#     * Security/Auth: `JWT_SECRET: str`, `JWT_ALGORITHM: str`, `ACCESS_TOKEN_EXPIRE_MINUTES: int`, `ADMIN_API_KEY: str`
#     * LLM & RAG: `ANTHROPIC_API_KEY: str | None`, `EMBEDDING_MODEL: str`, `EMBEDDING_DIM: int`
#     * Speech/Translation/AI: `SARVAM_API_KEY: str | None`, `SARVAM_CHAT_MODEL: str`, `SARVAM_STT_MODEL: str`, `SARVAM_TTS_MODEL: str`, `AUDIO_CACHE_DIR: str`
#     * WhatsApp & SMS: `WHATSAPP_TOKEN: str | None`, `WHATSAPP_PHONE_NUMBER_ID: str | None`, `WHATSAPP_VERIFY_TOKEN: str | None`, `WHATSAPP_APP_SECRET: str | None`,
#       `TWILIO_ACCOUNT_SID: str | None`, `TWILIO_AUTH_TOKEN: str | None`, `TWILIO_FROM: str | None`
#     * Earth Observation: `COPERNICUS_MARINE_USER: str | None`, `COPERNICUS_MARINE_PASSWORD: str | None`, `MOSDAC_USER: str | None`, `MOSDAC_PASSWORD: str | None`
#     * Safety & Behaviour: `MAX_FORECAST_AGE_H: int`, `TRIP_GRACE_MINUTES: int`, `NUMBER_CHANGE_COOLING_OFF_H: int`, `DEFAULT_LANGUAGE: str`, `TZ: str`, `CORS_ORIGINS: list[str]`, `OSRM_BASE_URL: str | None`
#   - `@lru_cache def get_settings() -> Settings`
# INPUTS:                Environment variables / `.env` file matching `.env.example`.
# OUTPUTS:               Immutable cached `Settings` singleton.
# CONNECTS TO:           .env.example, app/main.py, app/core/database.py, app/core/security.py, all services & adapters.
# DATA NOTES:            `TZ` defaults to `Asia/Kolkata`; `DEFAULT_LANGUAGE` defaults to `kn`; numeric operational parameters must come from env/config without inventing unverified defaults.
# GOTCHAS:               Parse comma-separated `CORS_ORIGINS` cleanly in a Pydantic validator so both JSON lists and CSV strings work in `.env`.
# TODO:                  1) Define `Settings` fields matching `.env.example` 2) Add `CORS_ORIGINS` validator 3) Implement cached `get_settings()`.

# FILE:                  backend/app/core/config.py
# PURPOSE:               Strongly typed application settings loaded from environment variables and `.env` via `pydantic-settings`.
# FEATURES:              Platform configuration across F1-F26
# TECH:                  `pydantic-settings` (`BaseSettings`, `SettingsConfigDict`), `functools.lru_cache`.
# CONNECTS TO:           .env.example, app/main.py, app/core/database.py, app/core/security.py, all services & adapters.

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Immutable application settings. Field names match `.env.example` exactly."""

    model_config = SettingsConfigDict(
        # Later files override earlier ones: works from repo root and from backend/.
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        env_ignore_empty=True,  # `KEY=` in .env is treated as unset (None / default)
        frozen=True,
        hide_input_in_errors=True,  # startup errors must not print secrets
    )

    # --- Database ---
    DATABASE_URL: str

    # --- Security / Auth ---
    JWT_SECRET: str = Field(min_length=32, repr=False)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=60, gt=0)
    ADMIN_API_KEY: str = Field(min_length=16, repr=False)

    # --- LLM & RAG ---
    GEMINI_API_KEY: str | None = Field(default=None, repr=False)
    GEMINI_MODEL: str = "gemini-2.5-flash"
    ANTHROPIC_API_KEY: str | None = Field(default=None, repr=False)
    EMBEDDING_MODEL: str
    EMBEDDING_DIM: int

    # --- Speech / Translation / AI (Sarvam AI) ---
    SARVAM_API_KEY: str | None = Field(default=None, repr=False)
    SARVAM_CHAT_MODEL: str = "sarvam-105b-conversations"
    SARVAM_STT_MODEL: str = "saaras:v3"
    SARVAM_TTS_MODEL: str = "bulbul:v3"
    AUDIO_CACHE_DIR: str = "./data/audio_cache"

    # --- Messaging (Twilio WhatsApp & SMS) ---
    WHATSAPP_BUSINESS_NUMBER: str | None = "+14155238886"
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = Field(default=None, repr=False)
    TWILIO_SMS_FROM: str | None = None
    TWILIO_WHATSAPP_FROM: str | None = "whatsapp:+14155238886"
    TWILIO_SANDBOX_NUMBER: str | None = "whatsapp:+14155238886"
    TWILIO_FROM: str | None = None  # Legacy SMS alias fallback
    DEFAULT_TEST_WHATSAPP_TO: str | None = "+918867767385"
    # --- Earth Observation ---
    COPERNICUS_MARINE_USER: str | None = None
    COPERNICUS_MARINE_PASSWORD: str | None = None
    MOSDAC_USER: str | None = None
    MOSDAC_PASSWORD: str | None = None

    # --- Safety & Behaviour (no invented defaults for operational thresholds) ---
    APP_ENV: str = "development"
    DEBUG: bool = True
    MAX_FORECAST_AGE_H: int = Field(gt=0)
    TRIP_GRACE_MINUTES: int = Field(ge=0)
    NUMBER_CHANGE_COOLING_OFF_H: int = Field(gt=0)
    DEFAULT_LANGUAGE: Literal["kn", "en", "hi"] = "kn"
    TZ: str = "Asia/Kolkata"
    # NoDecode stops pydantic-settings from forcing JSON parsing so CSV strings reach the validator.
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    OSRM_BASE_URL: str | None = None
    REDIS_URL: str | None = None

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def _ensure_asyncpg_driver(cls, value: str) -> str:
        """Normalise plain postgres URLs to the asyncpg driver scheme used by the runtime."""
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix):]
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Any) -> Any:
        """Accept a JSON list string, a comma-separated string, or an actual list."""
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return []
            if text.startswith("["):
                return json.loads(text)
            return [item.strip() for item in text.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the cached, immutable Settings singleton."""
    return Settings()  # type: ignore[call-arg]  # required fields come from the environment