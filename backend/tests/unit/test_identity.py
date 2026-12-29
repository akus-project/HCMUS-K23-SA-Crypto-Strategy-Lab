"""Synthetic issuer/JWKS contract for the researcher identity boundary."""

import asyncio
import json
from datetime import UTC, datetime

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa


@pytest.mark.asyncio
async def test_access_token_preserves_principal_when_email_changes() -> None:
    from lab.identity import OIDCVerifier

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    public["kid"] = "first"
    now = int(datetime.now(UTC).timestamp())
    claims = {
        "iss": "https://issuer.example.test",
        "sub": "researcher-1",
        "aud": "research-api",
        "scope": "research:access",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
        "email": "old@example.test",
    }

    async def issuer(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://issuer.example.test/jwks"
        return httpx.Response(200, json={"keys": [public]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        original = jwt.encode(
            claims, key, algorithm="RS256", headers={"kid": "first", "typ": "at+jwt"}
        )
        renamed = jwt.encode(
            {**claims, "email": "new@example.test"},
            key,
            algorithm="RS256",
            headers={"kid": "first", "typ": "at+jwt"},
        )
        first = await verifier.verify(original)
        assert first == await verifier.verify(renamed)
        assert "old@example.test" not in first
        assert "researcher-1" not in first


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("override", "header"),
    [
        ({"iss": "https://wrong.example.test"}, {}),
        ({"aud": "browser-client"}, {}),
        ({"scope": "openid profile"}, {}),
        ({"exp": 0}, {}),
        ({"nbf": 4102444800}, {}),
        ({"iat": 0, "exp": 4102444800}, {}),
        ({}, {"typ": "JWT"}),
        ({}, {"kid": "unknown"}),
    ],
)
async def test_unaccepted_token_cannot_establish_identity(
    override: dict[str, object], header: dict[str, str]
) -> None:
    from lab.identity import IdentityRejected, OIDCVerifier

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    public["kid"] = "first"
    now = int(datetime.now(UTC).timestamp())
    claims = {
        "iss": "https://issuer.example.test",
        "sub": "researcher-1",
        "aud": "research-api",
        "scope": "research:access",
        "iat": now,
        "nbf": now,
        "exp": now + 300,
        **override,
    }

    async def issuer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [public]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        token = jwt.encode(
            claims, key, algorithm="RS256", headers={"kid": "first", "typ": "at+jwt", **header}
        )
        with pytest.raises(IdentityRejected):
            await verifier.verify(token)


@pytest.mark.asyncio
@pytest.mark.parametrize("algorithm", ["none", "HS256"])
async def test_unsigned_or_wrong_algorithm_token_is_rejected_before_key_fetch(
    algorithm: str,
) -> None:
    from lab.identity import IdentityRejected, OIDCVerifier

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

    async def issuer(request: httpx.Request) -> httpx.Response:
        pytest.fail("unaccepted algorithm fetched verification keys")

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        token = jwt.encode(
            claims,
            "" if algorithm == "none" else "attacker-key-with-adequate-length-123",
            algorithm=algorithm,
            headers={"kid": "first", "typ": "at+jwt"},
        )
        with pytest.raises(IdentityRejected):
            await verifier.verify(token)


@pytest.mark.asyncio
async def test_oversized_access_token_is_rejected_before_key_fetch() -> None:
    from lab.identity import IdentityRejected, OIDCVerifier

    async def issuer(request: httpx.Request) -> httpx.Response:
        pytest.fail("oversized token fetched verification keys")

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        with pytest.raises(IdentityRejected):
            await verifier.verify("x" * 8193)


@pytest.mark.asyncio
async def test_new_issuer_key_is_accepted_after_bounded_jwks_refresh() -> None:
    from lab.identity import OIDCVerifier

    first_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    rotated_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    keys = []
    for kid, key in (("first", first_key), ("rotated", rotated_key)):
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
        public["kid"] = kid
        keys.append(public)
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
    published = [keys[0]]
    fetches = 0

    async def issuer(request: httpx.Request) -> httpx.Response:
        nonlocal fetches
        fetches += 1
        return httpx.Response(200, json={"keys": published})

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        first = jwt.encode(
            claims, first_key, algorithm="RS256", headers={"kid": "first", "typ": "at+jwt"}
        )
        rotated = jwt.encode(
            claims,
            rotated_key,
            algorithm="RS256",
            headers={"kid": "rotated", "typ": "at+jwt"},
        )
        principal = await verifier.verify(first)
        published = [keys[0], keys[1]]
        verifier._last_fetch -= 11
        assert await verifier.verify(rotated) == principal
        assert await verifier.verify(first) == principal
    assert fetches == 2


@pytest.mark.asyncio
async def test_unknown_kid_concurrent_requests_share_one_bounded_refresh() -> None:
    from lab.identity import IdentityRejected, OIDCVerifier

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = int(datetime.now(UTC).timestamp())
    token = jwt.encode(
        {
            "iss": "https://issuer.example.test",
            "sub": "researcher-1",
            "aud": "research-api",
            "scope": "research:access",
            "iat": now,
            "nbf": now,
            "exp": now + 300,
        },
        key,
        algorithm="RS256",
        headers={"kid": "unknown", "typ": "at+jwt"},
    )
    fetches = 0

    async def issuer(request: httpx.Request) -> httpx.Response:
        nonlocal fetches
        fetches += 1
        await asyncio.sleep(0)
        return httpx.Response(200, json={"keys": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        outcomes = await asyncio.gather(
            *(verifier.verify(token) for _ in range(20)), return_exceptions=True
        )
    assert all(isinstance(outcome, IdentityRejected) for outcome in outcomes)
    assert fetches == 1


@pytest.mark.asyncio
async def test_known_key_remains_usable_after_unknown_kid_refresh_outage() -> None:
    from lab.identity import IdentityRejected, OIDCVerifier

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    public["kid"] = "known"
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
    good = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "known", "typ": "at+jwt"})
    unknown = jwt.encode(
        claims, key, algorithm="RS256", headers={"kid": "rotated", "typ": "at+jwt"}
    )
    outage = False

    async def issuer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503 if outage else 200, json={"keys": [public]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(issuer)) as client:
        verifier = OIDCVerifier(
            issuer="https://issuer.example.test",
            audience="research-api",
            jwks_url="https://issuer.example.test/jwks",
            required_scope="research:access",
            client=client,
        )
        stable = await verifier.verify(good)
        verifier._last_fetch -= 11
        outage = True
        with pytest.raises(IdentityRejected):
            await verifier.verify(unknown)
        assert await verifier.verify(good) == stable
