"""Environment-backed process configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from lab.news.sentiment import FINBERT_MODEL_VERSION


class ConfigurationError(ValueError):
    """Raised when a required runtime setting is absent or invalid."""


@dataclass(frozen=True)
class OIDCSettings:
    issuer: str
    audience: str
    jwks_url: str
    required_scope: str


@dataclass(frozen=True)
class SentimentSearchApproval:
    approved: bool
    max_candidates: int


DEFAULT_SENTIMENT_SEARCH_MAX_CANDIDATES = 10
WORKLOAD_ROLES = {
    "api": "lab_api",
    "search": "lab_search",
    "projector": "lab_projector",
    "model": "lab_model",
}
LEGACY_SHARED_ROLE = "lab_app"


def environment_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def public_multi_user_requested() -> bool:
    return environment_flag("LAB_PUBLIC_MULTI_USER")


def workload_role() -> str | None:
    raw = os.environ.get("LAB_WORKLOAD_ROLE", "").strip()
    if not raw:
        return None
    if raw not in WORKLOAD_ROLES:
        raise ConfigurationError("LAB_WORKLOAD_ROLE must be api, search, projector or model")
    return raw


def secret_value(name: str) -> str | None:
    """Read one secret from a mounted file or the environment, never logging it."""
    file_key = f"{name}_FILE"
    file_path = os.environ.get(file_key, "").strip()
    if file_path:
        path = Path(file_path)
        if not path.is_file():
            raise ConfigurationError(f"{file_key} is not readable")
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise ConfigurationError(f"{file_key} is not readable") from error
        if not value:
            raise ConfigurationError(f"{file_key} is empty")
        return value
    value = os.environ.get(name, "").strip()
    return value or None


def sentiment_search_approval() -> SentimentSearchApproval:
    """Return explicit optional sentiment-search eligibility and candidate budget."""
    approved = os.environ.get("SENTIMENT_SEARCH_APPROVED", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    if not approved:
        return SentimentSearchApproval(False, 0)
    raw = os.environ.get("SENTIMENT_SEARCH_MAX_CANDIDATES", "").strip()
    if not raw:
        return SentimentSearchApproval(True, DEFAULT_SENTIMENT_SEARCH_MAX_CANDIDATES)
    if not raw.isdecimal():
        raise ConfigurationError("SENTIMENT_SEARCH_MAX_CANDIDATES must be a positive integer")
    value = int(raw)
    if value < 1 or value > 1000:
        raise ConfigurationError(
            "SENTIMENT_SEARCH_MAX_CANDIDATES must be an integer between 1 and 1000"
        )
    return SentimentSearchApproval(True, value)


def identity_mode() -> str:
    mode = os.environ.get("LAB_AUTH_MODE", "")
    if mode not in {"oidc", "trusted-demo"}:
        raise ConfigurationError("LAB_AUTH_MODE must be explicitly configured")
    return mode


def oidc_settings() -> OIDCSettings:
    values = [
        os.environ.get(key, "").strip()
        for key in (
            "LAB_OIDC_ISSUER",
            "LAB_OIDC_AUDIENCE",
            "LAB_OIDC_JWKS_URL",
            "LAB_OIDC_REQUIRED_SCOPE",
        )
    ]
    issuer, audience, jwks_url, scope = values
    if (
        not all(values)
        or not issuer.startswith("https://")
        or not jwks_url.startswith(issuer.rstrip("/") + "/")
    ):
        raise ConfigurationError("issuer-pinned OIDC settings must be configured")
    if os.environ.get("LAB_DEPLOYED") and issuer == "https://synthetic-issuer:8443":
        raise ConfigurationError("deployed API cannot trust the synthetic test issuer")
    return OIDCSettings(issuer, audience, jwks_url, scope)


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
    value = secret_value("DATABASE_URL")
    if not value:
        raise ConfigurationError("DATABASE_URL must be configured")
    if not value.startswith(("postgresql://", "postgresql+psycopg://")):
        raise ConfigurationError("DATABASE_URL must use PostgreSQL")
    role = workload_role()
    if public_multi_user_requested() and role is None:
        raise ConfigurationError(
            "LAB_WORKLOAD_ROLE must be configured for public multi-user workloads"
        )
    if role is not None:
        username = urlsplit(value).username
        if username != WORKLOAD_ROLES[role]:
            raise ConfigurationError("DATABASE_URL must use the configured workload role")
    return value


def redis_url() -> str | None:
    """Return the optional Redis Streams URL for non-authoritative projection relay."""
    value = os.environ.get("REDIS_URL", "").strip()
    return value or None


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
    """Return the pinned sentiment model_version used by API queries and snapshots."""
    override = os.environ.get("SENTIMENT_MODEL_VERSION", "").strip()
    if override:
        return override
    return FINBERT_MODEL_VERSION
