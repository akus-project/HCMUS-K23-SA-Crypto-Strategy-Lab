"""Authentication must deny before reaching any research repository."""

from datetime import UTC, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from lab import api
from lab.config import ConfigurationError, oidc_settings
from lab.identity import OIDCVerifier

pytestmark = pytest.mark.no_auto_auth


@pytest.mark.asyncio
async def test_protected_read_denies_without_auth_configuration_before_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LAB_AUTH_MODE", raising=False)

    async def accessed(*args: object, **kwargs: object) -> None:
        raise AssertionError("database reached before identity validation")

    monkeypatch.setattr(api.AsyncConnection, "connect", accessed)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://test"
    ) as client:
        response = await client.get("/api/experiments")
    assert response.status_code == 503
    assert response.json()["detail"] == "identity service unavailable"


@pytest.mark.asyncio
async def test_protected_submission_denies_missing_bearer_before_job_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "oidc")
    monkeypatch.setenv("LAB_OIDC_ISSUER", "https://issuer.example.test")
    monkeypatch.setenv("LAB_OIDC_AUDIENCE", "research-api")
    monkeypatch.setenv("LAB_OIDC_JWKS_URL", "https://issuer.example.test/jwks")
    monkeypatch.setenv("LAB_OIDC_REQUIRED_SCOPE", "research:access")

    async def accessed(*args: object, **kwargs: object) -> None:
        raise AssertionError("database reached before identity validation")

    monkeypatch.setattr(api.AsyncConnection, "connect", accessed)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app), base_url="http://test"
    ) as client:
        response = await client.post("/api/search-runs", json={})
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid access token"


@pytest.mark.asyncio
async def test_expired_tampered_unsigned_and_malformed_tokens_deny_before_database(
    monkeypatch: pytest.MonkeyPatch,
    synthetic_identity: tuple[object, dict[str, object]],
) -> None:
    key, jwk = synthetic_identity
    now = int(datetime.now(UTC).timestamp())
    claims = {
        "iss": "https://issuer.example.test",
        "sub": "researcher-1",
        "aud": "research-api",
        "scope": "research:access",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
    }

    async def jwks(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk]})

    monkeypatch.setenv("LAB_AUTH_MODE", "oidc")
    monkeypatch.setenv("LAB_OIDC_ISSUER", "https://issuer.example.test")
    monkeypatch.setenv("LAB_OIDC_AUDIENCE", "research-api")
    monkeypatch.setenv("LAB_OIDC_JWKS_URL", "https://issuer.example.test/jwks")
    monkeypatch.setenv("LAB_OIDC_REQUIRED_SCOPE", "research:access")

    async def accessed(*args: object, **kwargs: object) -> None:
        raise AssertionError("database reached before identity validation")

    monkeypatch.setattr(api.AsyncConnection, "connect", accessed)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    async with httpx.AsyncClient(transport=httpx.MockTransport(jwks)) as client:
        monkeypatch.setattr(
            api.app.state,
            "verifier",
            OIDCVerifier(
                issuer="https://issuer.example.test",
                audience="research-api",
                jwks_url="https://issuer.example.test/jwks",
                required_scope="research:access",
                client=client,
            ),
            raising=False,
        )
        tokens = [
            jwt.encode(
                {**claims, "iat": now - 300, "nbf": now - 300, "exp": now - 60},
                key,
                algorithm="RS256",
                headers={"kid": "synthetic-test", "typ": "at+jwt"},
            ),
            jwt.encode(
                claims,
                other_key,
                algorithm="RS256",
                headers={"kid": "synthetic-test", "typ": "at+jwt"},
            ),
            jwt.encode(
                claims,
                None,
                algorithm="none",
                headers={"kid": "synthetic-test", "typ": "at+jwt"},
            ),
            "not-a-signed-access-token",
        ]
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app), base_url="http://test"
        ) as api_client:
            responses = [
                await api_client.get(
                    "/api/experiments", headers={"Authorization": f"Bearer {token}"}
                )
                for token in tokens
            ]
    assert [(item.status_code, item.json()) for item in responses] == [
        (401, {"detail": "invalid access token"})
    ] * len(tokens)


@pytest.mark.asyncio
async def test_demo_lifespan_rejects_unverified_launcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.delattr(api.app.state, "trusted_demo_launcher", raising=False)
    with pytest.raises(ConfigurationError, match="loopback"):
        async with api._lifespan(api.app):
            pytest.fail("unsafe demo listener started")


@pytest.mark.asyncio
async def test_demo_lifespan_rejects_deployed_process_even_with_launcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.setenv("LAB_DEPLOYED", "1")
    monkeypatch.setattr(api.app.state, "trusted_demo_launcher", True, raising=False)
    with pytest.raises(ConfigurationError, match="loopback"):
        async with api._lifespan(api.app):
            pytest.fail("deployed demo listener started")


def test_deployed_api_rejects_synthetic_test_issuer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_DEPLOYED", "1")
    monkeypatch.setenv("LAB_AUTH_MODE", "oidc")
    monkeypatch.setenv("LAB_OIDC_ISSUER", "https://synthetic-issuer:8443")
    monkeypatch.setenv("LAB_OIDC_AUDIENCE", "research-api")
    monkeypatch.setenv("LAB_OIDC_JWKS_URL", "https://synthetic-issuer:8443/jwks")
    monkeypatch.setenv("LAB_OIDC_REQUIRED_SCOPE", "research:access")
    with pytest.raises(ConfigurationError, match="synthetic"):
        oidc_settings()


def test_local_demo_launcher_uses_loopback_without_proxy_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lab import local_demo

    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.delenv("LAB_DEPLOYED", raising=False)
    monkeypatch.delattr(api.app.state, "trusted_demo_launcher", raising=False)
    observed: list[tuple[str, bool]] = []

    def capture_run(app: object, *, host: str, port: int, proxy_headers: bool) -> None:
        assert app is api.app
        assert port == 8000
        observed.append((host, proxy_headers))

    monkeypatch.setattr(local_demo.uvicorn, "run", capture_run)
    local_demo.main()
    assert observed == [("127.0.0.1", False)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("host", "peer", "headers", "expected"),
    [
        ("127.0.0.1", "127.0.0.1", {}, 200),
        ("public.example", "127.0.0.1", {}, 503),
        ("127.0.0.1", "198.51.100.5", {}, 503),
        ("127.0.0.1", "127.0.0.1", {"X-Forwarded-Host": "public.example"}, 503),
        ("127.0.0.1", "127.0.0.1", {"Forwarded": "for=198.51.100.5"}, 503),
    ],
)
async def test_trusted_demo_denies_nonlocal_or_proxy_exposure(
    monkeypatch: pytest.MonkeyPatch,
    host: str,
    peer: str,
    headers: dict[str, str],
    expected: int,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.delenv("LAB_DEPLOYED", raising=False)
    monkeypatch.setattr(api.app.state, "trusted_demo_launcher", True, raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app, client=(peer, 1234)),
        base_url=f"http://{host}",
    ) as client:
        response = await client.get("/api/strategies", headers=headers)
    assert response.status_code == expected


@pytest.mark.asyncio
async def test_local_loopback_demo_remains_usable_without_public_gate_controls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LAB_AUTH_MODE", "trusted-demo")
    monkeypatch.delenv("LAB_DEPLOYED", raising=False)
    monkeypatch.delenv("LAB_PUBLIC_MULTI_USER", raising=False)
    monkeypatch.setattr(api.app.state, "trusted_demo_launcher", True, raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api.app, client=("127.0.0.1", 1234)),
        base_url="http://127.0.0.1",
    ) as client:
        response = await client.get("/api/strategies")
    assert response.status_code == 200
    assert response.json()["strategies"]
