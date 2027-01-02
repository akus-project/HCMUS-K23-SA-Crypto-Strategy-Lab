"""Fail-closed transport, origin and workload policy for multi-user deployment."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from lab.config import (
    LEGACY_SHARED_ROLE,
    WORKLOAD_ROLES,
    ConfigurationError,
    environment_flag,
    oidc_settings,
    secret_value,
)

_PRIVATE_HOST_SUFFIXES = (".local", ".internal", ".svc", ".cluster.local")
_DATABASE_SCHEMES = {"postgresql", "postgresql+psycopg"}
_DATABASE_TLS_MODES = {"require", "verify-ca", "verify-full"}


@dataclass(frozen=True)
class DeploymentDecision:
    public_multi_user_requested: bool
    public_multi_user_allowed: bool
    local_demo_allowed: bool
    approved_origins: tuple[str, ...]
    denied_reasons: tuple[str, ...]


def normalize_origin(raw: str) -> str | None:
    """Return a canonical exact HTTPS origin, or None for non-HTTPS/wildcard input."""
    value = raw.strip()
    if not value or "*" in value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port is not None and not 1 <= port <= 65535:
        return None
    if port == 443:
        port = None
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    netloc = host if port is None else f"{host}:{port}"
    return f"https://{netloc}"


def _approved_origins() -> tuple[tuple[str, ...], bool]:
    raw = os.environ.get("LAB_APPROVED_ORIGINS", "")
    if not raw.strip():
        return (), False
    origins: list[str] = []
    invalid = False
    for item in raw.split(","):
        normalized = normalize_origin(item)
        if normalized is None:
            invalid = True
        elif normalized not in origins:
            origins.append(normalized)
    return tuple(origins), invalid


def _host_is_private(host: str | None) -> bool:
    if not host:
        return False
    value = host.lower().rstrip(".")
    if value == "localhost":
        return True
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return "." not in value or any(value.endswith(suffix) for suffix in _PRIVATE_HOST_SUFFIXES)
    return address.is_loopback or address.is_private or address.is_link_local


def _url_host(url: str) -> str | None:
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    return parts.hostname.lower() if parts.hostname else None


def _url_username(url: str) -> str | None:
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    return parts.username


def _database_transport_valid(url: str) -> tuple[bool, bool]:
    """Return whether the database host is private and its TLS mode is encrypted."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False, False
    host = parts.hostname.lower() if parts.hostname else None
    private = _host_is_private(host)
    ssl_modes = parse_qs(parts.query).get("sslmode", [])
    encrypted = len(ssl_modes) == 1 and ssl_modes[0].lower() in _DATABASE_TLS_MODES
    return private, encrypted


def _add_reason(reasons: list[str], reason: str) -> None:
    if reason not in reasons:
        reasons.append(reason)


def evaluate_deployment_policy(expected_role: str | None = None) -> DeploymentDecision:
    """Evaluate the public deployment gate; absent configuration denies public traffic."""
    public_requested = environment_flag("LAB_PUBLIC_MULTI_USER")
    origins, origins_invalid = _approved_origins()
    if not public_requested:
        return DeploymentDecision(
            public_multi_user_requested=False,
            public_multi_user_allowed=False,
            local_demo_allowed=True,
            approved_origins=origins,
            denied_reasons=(),
        )

    reasons: list[str] = []
    if os.environ.get("LAB_AUTH_MODE", "").strip() != "oidc":
        _add_reason(reasons, "identity_mode_must_be_oidc")
    if not environment_flag("LAB_DEPLOYED"):
        _add_reason(reasons, "deployed_flag_missing")
    try:
        oidc_settings()
    except ConfigurationError:
        _add_reason(reasons, "oidc_configuration_invalid")

    if not environment_flag("LAB_EDGE_TLS"):
        _add_reason(reasons, "edge_tls_missing")
    if not origins or origins_invalid:
        _add_reason(reasons, "approved_origins_invalid")
    if not environment_flag("LAB_CROSS_ZONE_TLS"):
        _add_reason(reasons, "cross_zone_tls_missing")

    try:
        database_url = secret_value("DATABASE_URL")
    except ConfigurationError:
        database_url = None
        _add_reason(reasons, "database_configuration_invalid")
    if not database_url:
        _add_reason(reasons, "database_configuration_missing")
    else:
        parts = urlsplit(database_url)
        if parts.scheme not in _DATABASE_SCHEMES or not parts.hostname:
            _add_reason(reasons, "database_configuration_invalid")
        private, encrypted = _database_transport_valid(database_url)
        if not (environment_flag("LAB_DATABASE_PRIVATE") or environment_flag("LAB_DB_PRIVATE")):
            _add_reason(reasons, "database_private_endpoint_missing")
        if not private:
            _add_reason(reasons, "database_public_endpoint")
        if not encrypted:
            _add_reason(reasons, "database_tls_missing")

    role = os.environ.get("LAB_WORKLOAD_ROLE", "").strip()
    if not role:
        _add_reason(reasons, "workload_role_missing")
    elif role not in WORKLOAD_ROLES:
        _add_reason(reasons, "workload_role_invalid")
    else:
        if expected_role is not None and role != expected_role:
            _add_reason(reasons, "workload_role_mismatch")
        username = _url_username(database_url) if database_url else None
        if username == LEGACY_SHARED_ROLE:
            _add_reason(reasons, "legacy_shared_database_role")
        elif username != WORKLOAD_ROLES[role]:
            _add_reason(reasons, "workload_database_role_mismatch")

    redis_url = os.environ.get("REDIS_URL", "").strip()
    if redis_url:
        try:
            redis_parts = urlsplit(redis_url)
        except ValueError:
            redis_parts = None
        if redis_parts is None or redis_parts.scheme != "rediss":
            _add_reason(reasons, "broker_tls_missing")
        if not (
            environment_flag("LAB_BROKER_PRIVATE") or environment_flag("LAB_REDIS_PRIVATE")
        ):
            _add_reason(reasons, "broker_private_endpoint_missing")
        if redis_parts is None or not _host_is_private(redis_parts.hostname):
            _add_reason(reasons, "broker_public_endpoint")

    model_url = os.environ.get("MODEL_SERVICE_URL", "").strip()
    if model_url:
        try:
            model_parts = urlsplit(model_url)
        except ValueError:
            model_parts = None
        if model_parts is None or model_parts.scheme != "https":
            _add_reason(reasons, "model_tls_missing")
        if not environment_flag("LAB_MODEL_PRIVATE"):
            _add_reason(reasons, "model_private_endpoint_missing")
        if model_parts is None or not _host_is_private(model_parts.hostname):
            _add_reason(reasons, "model_public_endpoint")

    return DeploymentDecision(
        public_multi_user_requested=True,
        public_multi_user_allowed=not reasons,
        local_demo_allowed=False,
        approved_origins=origins,
        denied_reasons=tuple(reasons),
    )
