"""The internal fixture issues short-lived access tokens, not real credentials."""

import base64
import hashlib
import secrets

import jwt
import pytest


def test_synthetic_issuer_material_produces_access_token_and_public_jwks() -> None:
    from scripts.synthetic_oidc_issuer import create_issuer_material

    material = create_issuer_material()
    token = material.access_token()
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "RS256"
    assert header["typ"] == "at+jwt"
    assert header["kid"] == material.jwks["keys"][0]["kid"]
    assert b"PRIVATE KEY" not in material.certificate
    assert "d" not in material.jwks["keys"][0]


def test_synthetic_code_is_single_use_and_bound_to_pkce_client_and_callback() -> None:
    from scripts.synthetic_oidc_issuer import SyntheticCodeIssuer, create_issuer_material

    issuer = SyntheticCodeIssuer(create_issuer_material())
    verifier = secrets.token_urlsafe(32)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    callback = "http://127.0.0.1:4173/auth/callback"
    code = issuer.issue_code(
        client_id="synthetic-research-web",
        redirect_uri=callback,
        scope="research:access",
        response_type="code",
        code_challenge=challenge,
        code_challenge_method="S256",
    )
    assert code is not None
    assert (
        issuer.exchange_code(
            code=code,
            client_id="synthetic-research-web",
            redirect_uri=callback,
            code_verifier="wrong-verifier",
        )
        is None
    )
    assert (
        issuer.exchange_code(
            code=code,
            client_id="synthetic-research-web",
            redirect_uri=callback,
            code_verifier=verifier,
        )
        is None
    )

    code = issuer.issue_code(
        client_id="synthetic-research-web",
        redirect_uri=callback,
        scope="research:access",
        response_type="code",
        code_challenge=challenge,
        code_challenge_method="S256",
    )
    assert code is not None
    token = issuer.exchange_code(
        code=code,
        client_id="synthetic-research-web",
        redirect_uri=callback,
        code_verifier=verifier,
    )
    assert isinstance(token, str)
    assert jwt.get_unverified_header(token)["typ"] == "at+jwt"
    assert (
        issuer.exchange_code(
            code=code,
            client_id="synthetic-research-web",
            redirect_uri=callback,
            code_verifier=verifier,
        )
        is None
    )


def test_synthetic_code_rejects_other_clients_redirects_or_challenge_methods() -> None:
    from scripts.synthetic_oidc_issuer import SyntheticCodeIssuer, create_issuer_material

    issuer = SyntheticCodeIssuer(create_issuer_material())
    valid = {
        "client_id": "synthetic-research-web",
        "redirect_uri": "http://127.0.0.1:4173/auth/callback",
        "scope": "research:access",
        "response_type": "code",
        "code_challenge": "A" * 43,
        "code_challenge_method": "S256",
    }
    for key, bad in (
        ("client_id", "unregistered"),
        ("redirect_uri", "http://localhost:4173/auth/callback"),
        ("scope", "research:admin"),
        ("response_type", "token"),
        ("code_challenge", ""),
        ("code_challenge_method", "plain"),
    ):
        assert issuer.issue_code(**{**valid, key: bad}) is None


def test_synthetic_code_expires_without_issuing_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scripts import synthetic_oidc_issuer as fixture

    issuer = fixture.SyntheticCodeIssuer(fixture.create_issuer_material())
    verifier = secrets.token_urlsafe(32)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    now = 1_000.0
    monkeypatch.setattr(fixture, "monotonic", lambda: now)
    code = issuer.issue_code(
        client_id="synthetic-research-web",
        redirect_uri="http://127.0.0.1:4173/auth/callback",
        scope="research:access",
        response_type="code",
        code_challenge=challenge,
        code_challenge_method="S256",
    )
    assert code is not None
    now += 121
    assert (
        issuer.exchange_code(
            code=code,
            client_id="synthetic-research-web",
            redirect_uri="http://127.0.0.1:4173/auth/callback",
            code_verifier=verifier,
        )
        is None
    )
