"""Container-to-container synthetic issuer acceptance; no external IdP."""

import base64
import hashlib
import os
import secrets
import ssl
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

pytestmark = pytest.mark.no_auto_auth


def test_live_research_routes_require_synthetic_access_token() -> None:
    with httpx.Client(base_url=os.environ["API_BASE_URL"], timeout=4) as api:
        for path in ("/api/strategies", "/api/experiments", "/api/leaderboard"):
            missing = api.get(path)
            assert missing.status_code == 401
            cookie = api.get(path, headers={"Cookie": "session=synthetic"})
            assert cookie.status_code == 401
            invalid = api.get(path, headers={"Authorization": "Bearer invalid"})
            assert invalid.status_code == 401
        work = api.post("/api/search-runs", json={}, headers={"Authorization": "Bearer invalid"})
        assert work.status_code == 401


def test_live_issuer_tls_and_access_token_open_research_catalog() -> None:
    context = ssl.create_default_context(cafile="/issuer/bundle.pem")
    with httpx.Client(verify=context, timeout=4) as issuer:
        response = issuer.get(os.environ["LAB_TEST_TOKEN_URL"])
        response.raise_for_status()
        token = response.json()["access_token"]
    with httpx.Client(
        base_url=os.environ["API_BASE_URL"],
        headers={"Authorization": f"Bearer {token}"},
        timeout=4,
    ) as api:
        response = api.get("/api/strategies")
    assert response.status_code == 200
    assert response.json()["strategies"]


def test_live_browser_pkce_code_and_bearer_proxy_are_single_use() -> None:
    verifier = secrets.token_urlsafe(32)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    state = secrets.token_urlsafe(32)
    callback = "http://127.0.0.1:4173/auth/callback"
    with httpx.Client(base_url=os.environ["WEB_BASE_URL"], timeout=6) as web:
        authorization = web.get(
            "/auth/authorize",
            params={
                "client_id": "synthetic-research-web",
                "redirect_uri": callback,
                "scope": "research:access",
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
            },
            headers={"Host": "127.0.0.1:4173"},
            follow_redirects=False,
        )
        assert authorization.status_code == 302, authorization.text
        redirect = urlsplit(authorization.headers["location"])
        assert (redirect.scheme, redirect.netloc, redirect.path) == (
            "http",
            "127.0.0.1:4173",
            "/auth/callback",
        )
        query = parse_qs(redirect.query)
        assert query["state"] == [state]
        assert len(query["code"]) == 1
        fields = {
            "grant_type": "authorization_code",
            "client_id": "synthetic-research-web",
            "redirect_uri": callback,
            "code": query["code"][0],
            "code_verifier": verifier,
        }
        exchanged = web.post(
            "/auth/token",
            data=fields,
            headers={"Host": "127.0.0.1:4173", "Origin": "http://127.0.0.1:4173"},
        )
        assert exchanged.status_code == 200, exchanged.text
        token = exchanged.json()["access_token"]
        replayed = web.post(
            "/auth/token",
            data=fields,
            headers={"Host": "127.0.0.1:4173", "Origin": "http://127.0.0.1:4173"},
        )
        assert replayed.status_code == 400
        assert web.get("/token", headers={"Host": "127.0.0.1:4173"}).status_code == 404
        denied = web.get("/api/strategies", headers={"Host": "127.0.0.1:4173"})
        assert denied.status_code == 401
        opened = web.get(
            "/api/strategies",
            headers={"Host": "127.0.0.1:4173", "Authorization": f"Bearer {token}"},
        )
        assert opened.status_code == 200, opened.text
        assert opened.json()["strategies"]


def test_synthetic_browser_callback_blocks_referrer_and_inline_scripts() -> None:
    with httpx.Client(base_url=os.environ["WEB_BASE_URL"], timeout=4) as web:
        callback = web.get(
            "/auth/callback?code=synthetic-code&state=synthetic-state",
            headers={"Host": "127.0.0.1:4173"},
        )
    assert callback.status_code == 200
    assert callback.headers["cache-control"] == "no-store"
    assert callback.headers["referrer-policy"] == "no-referrer"
    policy = callback.headers["content-security-policy"]
    assert "script-src 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "'unsafe-inline'" not in policy.split("script-src", 1)[1].split(";", 1)[0]
