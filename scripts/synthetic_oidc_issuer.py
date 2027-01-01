"""Disposable TLS issuer/JWKS fixture, confined to the Compose test network."""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import secrets
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import ClassVar
from urllib.parse import parse_qs, urlencode, urlsplit

import certifi
import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ISSUER = "https://synthetic-issuer:8443"
CLIENT_ID = "synthetic-research-web"
CALLBACK = "http://127.0.0.1:4173/auth/callback"
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43,128}\Z")
VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}\Z")


@dataclass(frozen=True)
class IssuerMaterial:
    signing_key: rsa.RSAPrivateKey
    jwks: dict[str, list[dict[str, object]]]
    certificate: bytes
    tls_key: bytes

    def access_token(self) -> str:
        now = int(datetime.now(UTC).timestamp())
        return jwt.encode(
            {
                "iss": ISSUER,
                "sub": "synthetic-researcher",
                "aud": "research-api",
                "scope": "research:access",
                "iat": now,
                "nbf": now,
                "exp": now + 300,
            },
            self.signing_key,
            algorithm="RS256",
            headers={"kid": "synthetic-test", "typ": "at+jwt"},
        )


def create_issuer_material() -> IssuerMaterial:
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tls_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "synthetic-issuer")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(tls_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("synthetic-issuer"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(tls_key, hashes.SHA256())
    )
    public: dict[str, object] = json.loads(
        jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key())
    )
    public["kid"] = "synthetic-test"
    public["alg"] = "RS256"
    public["use"] = "sig"
    return IssuerMaterial(
        signing_key=signing_key,
        jwks={"keys": [public]},
        certificate=certificate.public_bytes(serialization.Encoding.PEM),
        tls_key=tls_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )


class SyntheticCodeIssuer:
    """Bounded, single-use PKCE codes for the disposable local fixture."""

    def __init__(self, material: IssuerMaterial) -> None:
        self._material = material
        self._codes: dict[str, tuple[str, float]] = {}
        self._lock = Lock()

    def issue_code(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        scope: str,
        response_type: str,
        code_challenge: str,
        code_challenge_method: str,
    ) -> str | None:
        if (
            client_id != CLIENT_ID
            or redirect_uri != CALLBACK
            or scope != "research:access"
            or response_type != "code"
            or code_challenge_method != "S256"
            or CHALLENGE.fullmatch(code_challenge) is None
        ):
            return None
        with self._lock:
            now = monotonic()
            self._codes = {key: value for key, value in self._codes.items() if value[1] > now}
            if len(self._codes) >= 128:
                return None
            code = secrets.token_urlsafe(32)
            self._codes[code] = (code_challenge, now + 120)
            return code

    def exchange_code(
        self, *, code: str, client_id: str, redirect_uri: str, code_verifier: str
    ) -> str | None:
        if client_id != CLIENT_ID or redirect_uri != CALLBACK:
            return None
        with self._lock:
            record = self._codes.pop(code, None)
        if record is None or record[1] <= monotonic() or VERIFIER.fullmatch(code_verifier) is None:
            return None
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        if not secrets.compare_digest(record[0], challenge):
            return None
        return self._material.access_token()


class IssuerHandler(BaseHTTPRequestHandler):
    material: ClassVar[IssuerMaterial]
    codes: ClassVar[SyntheticCodeIssuer]

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path == "/auth/authorize":
            query = parse_qs(url.query, keep_blank_values=True)
            if any(len(values) != 1 for values in query.values()):
                self.send_error(400)
                return
            state = query.get("state", [""])[0]
            if not 32 <= len(state) <= 128 or CHALLENGE.fullmatch(state) is None:
                self.send_error(400)
                return
            code = self.codes.issue_code(
                client_id=query.get("client_id", [""])[0],
                redirect_uri=query.get("redirect_uri", [""])[0],
                scope=query.get("scope", [""])[0],
                response_type=query.get("response_type", [""])[0],
                code_challenge=query.get("code_challenge", [""])[0],
                code_challenge_method=query.get("code_challenge_method", [""])[0],
            )
            if code is None:
                self.send_error(400)
                return
            self.send_response(302)
            self.send_header("Location", f"{CALLBACK}?{urlencode({'code': code, 'state': state})}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        if self.path == "/health":
            content = b"ok"
        elif self.path == "/jwks":
            content = json.dumps(self.material.jwks).encode()
        elif self.path == "/token":
            content = json.dumps({"access_token": self.material.access_token()}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self) -> None:
        if (
            self.path != "/auth/token"
            or self.headers.get("Content-Type") != "application/x-www-form-urlencoded"
        ):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 2048:
            self.send_error(400)
            return
        fields = parse_qs(
            self.rfile.read(length).decode("ascii", errors="replace"), keep_blank_values=True
        )
        if any(len(values) != 1 for values in fields.values()) or fields.get("grant_type") != [
            "authorization_code"
        ]:
            self.send_error(400)
            return
        token = self.codes.exchange_code(
            code=fields.get("code", [""])[0],
            client_id=fields.get("client_id", [""])[0],
            redirect_uri=fields.get("redirect_uri", [""])[0],
            code_verifier=fields.get("code_verifier", [""])[0],
        )
        if token is None:
            self.send_error(400)
            return
        content = json.dumps(
            {"access_token": token, "token_type": "Bearer", "expires_in": 300}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    material = create_issuer_material()
    IssuerHandler.material = material
    IssuerHandler.codes = SyntheticCodeIssuer(material)
    Path("/issuer/ca.pem").write_bytes(material.certificate)
    Path("/issuer/bundle.pem").write_bytes(
        Path(certifi.where()).read_bytes() + b"\n" + material.certificate
    )
    Path("/tmp/issuer.key").write_bytes(material.tls_key)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/issuer/ca.pem", "/tmp/issuer.key")
    server = ThreadingHTTPServer(("0.0.0.0", 8443), IssuerHandler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
