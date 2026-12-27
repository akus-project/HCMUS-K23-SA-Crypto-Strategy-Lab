"""Environment-backed process configuration."""

from __future__ import annotations

import os
from pathlib import Path

from lab.news.sentiment import FINBERT_MODEL_VERSION

GEMINI_SENTIMENT_MODEL = "gemini-3.5-flash-lite"


class ConfigurationError(ValueError):
    """Raised when a required runtime setting is absent or invalid."""


def _bounded_search_setting(name: str, *, maximum: int, default: int | None) -> int | None:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    if not raw.isdecimal():
        raise ConfigurationError(f"{name} must be an integer between 1 and {maximum}")
    value = int(raw)
    if not 1 <= value <= maximum:
        raise ConfigurationError(f"{name} must be an integer between 1 and {maximum}")
    return value


def search_candidate_window() -> int | None:
    return _bounded_search_setting("SEARCH_CANDIDATE_WINDOW", maximum=4, default=None)


def search_global_active_evaluations() -> int:
    value = _bounded_search_setting("SEARCH_GLOBAL_ACTIVE_EVALUATIONS", maximum=8, default=8)
    assert value is not None
    return value


def database_url() -> str:
    """Return the configured database URL without exposing credentials in errors."""
    value = os.environ.get("DATABASE_URL", "").strip()
    if not value:
        raise ConfigurationError("DATABASE_URL must be configured")
    if not value.startswith(("postgresql://", "postgresql+psycopg://")):
        raise ConfigurationError("DATABASE_URL must use PostgreSQL")
    return value


def gemini_api_key() -> str | None:
    """Return GEMINI_API_KEY from the environment or backend/.env if configured."""
    direct = os.environ.get("GEMINI_API_KEY", "").strip()
    if direct:
        return direct
    for candidate in (Path(__file__).resolve().parents[2] / ".env", Path.cwd() / ".env"):
        if not candidate.is_file():
            continue
        for raw_line in candidate.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "GEMINI_API_KEY":
                cleaned = value.strip().strip("'\"")
                if cleaned:
                    return cleaned
    return None


def active_sentiment_model_version() -> str:
    """Return the sentiment model_version used by API queries and snapshots."""
    override = os.environ.get("SENTIMENT_MODEL_VERSION", "").strip()
    if override:
        return override
    if gemini_api_key() is not None:
        return GEMINI_SENTIMENT_MODEL
    return FINBERT_MODEL_VERSION
