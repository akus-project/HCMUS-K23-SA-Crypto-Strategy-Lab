"""API fail-closed public multi-user ingress policy tests."""

from __future__ import annotations

import httpx
import pytest

from lab import api
from lab.config import ConfigurationError


def configure_public(
    monkeypatch: pytest.MonkeyPatch, **overrides: str
) -> None:
    values = {
        "LAB_PUBLIC_MULTI_USER": "1",
        "LAB_DEPLOYED": "1",
        "LAB_AUTH_MODE": "oidc",
        "LAB_OIDC_ISSUER": "https://issuer.example.test",
        "LAB_OIDC_AUDIENCE": "research-api",
        "LAB_OIDC_JWKS_URL": "https://issuer.example.test/jwks",
        "LAB_OIDC_REQUIRED_SCOPE": "research:access",
        "LAB_EDGE_TLS": "1",
        "LAB_APPROVED_ORIGINS": "https://app.example.test",
        "LAB_CROSS_ZONE_TLS": "1",
        "LAB_DATABASE_PRIVATE": "1",
        "LAB_WORKLOAD_ROLE": "api",
        "DATABASE_URL": (
            "postgresql://lab_api:database-secret@db.internal:5432/crypto_strategy_lab"
            "?sslmode=verify-full"
        ),
    }
    values.update(overrides)
    for key, value in values.items():
        if value:
            monkeypatch.setenv(key, value)
        else:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("MODEL_SERVICE_URL", raising=False)


@pytest.mark.asyncio
async def test_public_plaintext_and_unapproved_origin_are_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_public(monkeypatch)
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://api.example.test"
    ) as client:
        plaintext = await client.get("/api/strategies")
    assert plaintext.status_code == 403
    assert plaintext.json() == {"detail": "TLS required"}

    async with httpx.AsyncClient(
        transport=transport, base_url="https://api.example.test"
    ) as client:
        unapproved = await client.get(
            "/api/strategies", headers={"Origin": "https://attacker.example.test"}
        )
        approved = await client.get(
            "/api/strategies", headers={"Origin": "https://app.example.test"}
        )
    assert unapproved.status_code == 403
    assert unapproved.json() == {"detail": "origin not approved"}
    assert approved.status_code == 200
    assert approved.json()["strategies"]


@pytest.mark.asyncio
async def test_incomplete_public_isolation_denies_api_and_readiness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_public(monkeypatch, LAB_EDGE_TLS="", LAB_DATABASE_PRIVATE="")
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://api.example.test"
    ) as client:
        denied = await client.get(
            "/api/strategies", headers={"Origin": "https://app.example.test"}
        )
        readiness = await client.get("/readyz")
    assert denied.status_code == 503
    assert denied.json() == {"detail": "public multi-user deployment gate denied"}
    assert readiness.status_code == 503
    assert readiness.json() == {"status": "not_ready"}


@pytest.mark.asyncio
async def test_public_lifespan_fails_closed_when_isolation_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_public(monkeypatch, LAB_APPROVED_ORIGINS="http://app.example.test")
    with pytest.raises(ConfigurationError, match="deployment gate denied"):
        async with api._lifespan(api.app):
            pytest.fail("public multi-user API started without approved origins")
