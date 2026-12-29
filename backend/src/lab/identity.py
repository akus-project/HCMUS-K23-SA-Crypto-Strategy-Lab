"""Issuer-pinned access-token verification; no browser or owner authority."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time

import httpx
import jwt


class IdentityRejected(ValueError):
    """Credentials did not establish a researcher identity."""


class OIDCVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        audience: str,
        jwks_url: str,
        required_scope: str,
        client: httpx.AsyncClient,
    ) -> None:
        if not all((issuer, audience, jwks_url, required_scope)):
            raise ValueError("identity verifier requires pinned issuer configuration")
        if not issuer.startswith("https://") or not jwks_url.startswith(issuer.rstrip("/") + "/"):
            raise ValueError("JWKS must belong to the HTTPS issuer")
        self._issuer = issuer
        self._audience = audience
        self._jwks_url = jwks_url
        self._scope = required_scope
        self._client = client
        self._keys: dict[str, jwt.PyJWK] = {}
        self._expires_at = 0.0
        self._last_fetch = 0.0
        self._lock = asyncio.Lock()

    async def _refresh(self) -> None:
        try:
            async with self._client.stream("GET", self._jwks_url, timeout=2) as response:
                response.raise_for_status()
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > 65536:
                        raise IdentityRejected("verification unavailable")
            document = json.loads(content)
            if not isinstance(document, dict) or not isinstance(document.get("keys"), list):
                raise IdentityRejected("verification unavailable")
            keys: dict[str, jwt.PyJWK] = {}
            for entry in document["keys"]:
                if not isinstance(entry, dict):
                    raise IdentityRejected("verification unavailable")
                kid = entry.get("kid")
                if (
                    not isinstance(kid, str)
                    or not 0 < len(kid) <= 128
                    or kid in keys
                    or entry.get("kty") != "RSA"
                    or entry.get("use", "sig") != "sig"
                    or entry.get("alg", "RS256") != "RS256"
                ):
                    raise IdentityRejected("verification unavailable")
                keys[kid] = jwt.PyJWK(entry, algorithm="RS256")
            self._keys = keys
            self._expires_at = time.monotonic() + 300
        except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError) as error:
            if time.monotonic() >= self._expires_at:
                self._keys = {}
                self._expires_at = 0
            raise IdentityRejected("verification unavailable") from error
        finally:
            self._last_fetch = time.monotonic()

    async def _key(self, kid: str) -> jwt.PyJWK:
        async with self._lock:
            now = time.monotonic()
            if now >= self._expires_at:
                await self._refresh()
            elif kid not in self._keys and now - self._last_fetch >= 10:
                await self._refresh()
            try:
                return self._keys[kid]
            except KeyError as error:
                raise IdentityRejected("unknown verification key") from error

    async def verify(self, token: str) -> str:
        if not token or len(token) > 8192:
            raise IdentityRejected("invalid access token")
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (
                header.get("alg") != "RS256"
                or header.get("typ") != "at+jwt"
                or not isinstance(kid, str)
                or not 0 < len(kid) <= 128
                or any(name in header for name in ("jku", "jwk", "x5u"))
            ):
                raise IdentityRejected("invalid access token")
            key = await self._key(kid)
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self._issuer,
                audience=self._audience,
                options={
                    "require": ["iss", "sub", "aud", "exp", "iat", "nbf", "scope"],
                    "verify_exp": False,
                },
                leeway=30,
            )
            issued = claims["iat"]
            expiry = claims["exp"]
            if (
                isinstance(issued, bool)
                or isinstance(expiry, bool)
                or not isinstance(issued, (int, float))
                or not isinstance(expiry, (int, float))
                or expiry <= time.time()
                or not 0 < expiry - issued <= 900
                or not isinstance(claims["sub"], str)
                or not claims["sub"]
                or not isinstance(claims["scope"], str)
                or self._scope not in claims["scope"].split()
            ):
                raise IdentityRejected("invalid access token")
            subject = claims["sub"]
        except (jwt.PyJWTError, ValueError, TypeError, KeyError) as error:
            raise IdentityRejected("invalid access token") from error
        digest = hashlib.sha256(f"{self._issuer}\x00{subject}".encode()).hexdigest()
        return f"oidc:{digest}"
