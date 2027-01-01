"""Isolated synthetic access tokens for existing API behavior tests."""

import hashlib
import json
import os
import ssl
from datetime import UTC, datetime
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from lab import api
from lab.identity import OIDCVerifier

SYNTHETIC_OWNER = (
    "oidc:" + hashlib.sha256(b"https://issuer.example.test\x00synthetic-researcher").hexdigest()
)
LIVE_SYNTHETIC_OWNER = (
    "oidc:" + hashlib.sha256(b"https://synthetic-issuer:8443\x00synthetic-researcher").hexdigest()
)


@pytest.fixture(scope="session")
def synthetic_identity() -> tuple[object, dict[str, object]]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk: dict[str, object] = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk["kid"] = "synthetic-test"
    return key, jwk


@pytest.fixture(autouse=True)
async def authenticated_existing_api_tests(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    synthetic_identity: tuple[object, dict[str, object]],
) -> Any:
    if request.node.get_closest_marker("no_auto_auth"):
        yield
        return
    key, jwk = synthetic_identity
    issuer = "https://issuer.example.test"
    now = int(datetime.now(UTC).timestamp())
    token = jwt.encode(
        {
            "iss": issuer,
            "sub": "synthetic-researcher",
            "aud": "research-api",
            "scope": "research:access",
            "iat": now,
            "nbf": now,
            "exp": now + 300,
        },
        key,
        algorithm="RS256",
        headers={"kid": "synthetic-test", "typ": "at+jwt"},
    )

    async def jwks(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [jwk]})

    live_token: str | None = None
    if "integration" in request.node.path.parts:
        context = ssl.create_default_context(cafile="/issuer/bundle.pem")
        with httpx.Client(verify=context, timeout=3) as issuer_client:
            response = issuer_client.get(os.environ["LAB_TEST_TOKEN_URL"])
            response.raise_for_status()
            live_token = str(response.json()["access_token"])

    original_init = httpx.AsyncClient.__init__
    original_sync_init = httpx.Client.__init__

    def with_synthetic_auth(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> None:
        transport = kwargs.get("transport")
        if isinstance(transport, httpx.ASGITransport) and transport.app is api.app:
            headers = dict(kwargs.get("headers") or {})
            headers.setdefault("Authorization", f"Bearer {token}")
            kwargs["headers"] = headers
        elif live_token and str(kwargs.get("base_url", "")).rstrip("/") == os.environ.get(
            "API_BASE_URL", ""
        ):
            headers = dict(kwargs.get("headers") or {})
            headers.setdefault("Authorization", f"Bearer {live_token}")
            kwargs["headers"] = headers
        original_init(self, *args, **kwargs)

    def with_synthetic_auth_sync(self: httpx.Client, *args: Any, **kwargs: Any) -> None:
        if live_token and str(kwargs.get("base_url", "")).rstrip("/") == os.environ.get(
            "API_BASE_URL", ""
        ):
            headers = dict(kwargs.get("headers") or {})
            headers.setdefault("Authorization", f"Bearer {live_token}")
            kwargs["headers"] = headers
        original_sync_init(self, *args, **kwargs)

    monkeypatch.setenv("LAB_AUTH_MODE", "oidc")
    monkeypatch.setenv("LAB_OIDC_ISSUER", issuer)
    monkeypatch.setenv("LAB_OIDC_AUDIENCE", "research-api")
    monkeypatch.setenv("LAB_OIDC_JWKS_URL", f"{issuer}/jwks")
    monkeypatch.setenv("LAB_OIDC_REQUIRED_SCOPE", "research:access")
    async with httpx.AsyncClient(transport=httpx.MockTransport(jwks)) as client:
        monkeypatch.setattr(
            api.app.state,
            "verifier",
            OIDCVerifier(
                issuer=issuer,
                audience="research-api",
                jwks_url=f"{issuer}/jwks",
                required_scope="research:access",
                client=client,
            ),
            raising=False,
        )
        monkeypatch.setattr(httpx.AsyncClient, "__init__", with_synthetic_auth)
        monkeypatch.setattr(httpx.Client, "__init__", with_synthetic_auth_sync)
        yield
