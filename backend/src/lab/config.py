"""Environment-backed process configuration."""

from __future__ import annotations

import os


class ConfigurationError(ValueError):
    """Raised when a required runtime setting is absent or invalid."""


def database_url() -> str:
    """Return the configured database URL without exposing credentials in errors."""
    value = os.environ.get("DATABASE_URL", "").strip()
    if not value:
        raise ConfigurationError("DATABASE_URL must be configured")
    if not value.startswith(("postgresql://", "postgresql+psycopg://")):
        raise ConfigurationError("DATABASE_URL must use PostgreSQL")
    return value
