# V2.8 / #99 — issuer and client policy for review

**Status: backend dependency and issuer-neutral implementation policy approved by Khoa at
07:07 ICT; synthetic-only browser flow and sign-in mockup v0.2 approved at 09:48 ICT
on 2026-12-29. Actual issuer/client registration and deployed browser UI are not approved.** This document
does not register an application, choose a provider, enable an endpoint, or approve public
access. The [identity change](../../openspec/changes/archive/2026-12-29-v28-validate-research-identity/design.md)
and [security target](security-v2-8.md) remain the authority for scope.

## Proposed boundary

| Decision | Proposed policy | Approval needed before implementation |
| --- | --- | --- |
| Issuer and tenant | One explicitly pinned HTTPS OIDC issuer/tenant; reject aliases and unlisted issuers. Discovery and JWKS must belong to that issuer. | Exact issuer URL, tenant policy, ownership and account/quota arrangements. No real account or credentials for the synthetic local tests. |
| Browser client | Public client, authorization-code + PKCE (S256); no client secret in the browser, implicit flow, password flow, or token in URL after callback processing. | Exact registered client ID and allowed grant/response types. |
| Redirects and origins | Exact HTTPS redirect URI(s) and exact browser origin(s), without wildcard origins; separate loopback-only development redirect if needed. Match callback state and nonce where applicable. | Exact deployed and local redirect URI(s), origins and CSP before browser implementation. |
| API token | JWT **access** token intended for this API; pin issuer and API audience, allow only a selected asymmetric algorithm, require non-empty `sub`, `exp`, bounded `iat`/`nbf`, and required research scope. Reject ID tokens, unsigned tokens and email-derived identity. | Exact API audience, algorithm, scope name, maximum token lifetime, clock skew, issuer's access-token profile and revocation expectations. |
| Key rotation | Fetch only pinned issuer JWKS over HTTPS with bounded timeout, size and cache lifetime; accept a verified known key until token expiry, refresh at most once on unknown `kid`, deny on refresh failure or unverifiable keys. Never use a token-supplied key URL. | JWKS URI/discovery choice, rotation overlap and cache/refresh bounds. |
| Session | Keep access token in memory; on expiry reauthenticate or deny. No browser storage, cookie fallback, refresh-token persistence, token in logs or WebSocket URL. | Expected session lifetime and redirect/logout experience. |
| Local demo | Distinct, explicitly enabled principal only on loopback-bound, non-deployed process; never a fallback from token failure. | Exact environment/deployment flag and bind contract before runtime configuration is added. |

## Approved backend choice and exact proposed implementation pins

Khoa approved `PyJWT[crypto]`, issuer-neutral configuration, and synthetic issuer/JWKS fixtures
at 07:07 ICT. The exact implementation choices below are documented **before runtime edits**;
they do not select a production issuer or approve public access.

| Setting / bound | Choice for #99 backend |
| --- | --- |
| Dependency | `PyJWT[crypto]==2.15.1`, with resolved transitive versions recorded by the generated `uv.lock`; replaces the originally approved 2.10.1 pin following the 2026 advisories: [GHSA-x33g-cr3x-6449](https://github.com/advisories/GHSA-x33g-cr3x-6449), [GHSA-42vr-xj54-vc7v](https://github.com/advisories/GHSA-42vr-xj54-vc7v), and the [published PyPI 2.15.1 metadata](https://pypi.org/project/PyJWT/2.15.1/) |
| `LAB_AUTH_MODE` | Required: `oidc` or `trusted-demo`; no implicit demo fallback |
| `LAB_OIDC_ISSUER`, `LAB_OIDC_AUDIENCE`, `LAB_OIDC_JWKS_URL` | Required in `oidc`; pin exact values, HTTPS except synthetic loopback fixture |
| `LAB_OIDC_REQUIRED_SCOPE` | Required in `oidc`; exact token scope string, not email/role inference |
| Signature and token type | RS256 only; protected header `typ=at+jwt`, non-empty `kid`; reject `typ=JWT` ID tokens even with a valid signature |
| Claims and lifetime | Require `iss`, `sub`, `aud`, `exp`, `iat`, `nbf`, `scope`; `exp - iat` ≤ 900 seconds; 30-second clock leeway for `nbf`/`iat`, never extend expiry beyond signed `exp` |
| Resource bounds | Bearer token ≤ 8 KiB; JWKS response ≤ 64 KiB, fetch timeout 2 seconds, known-key cache ≤ 300 seconds |
| Rotation | One refresh per unknown `kid`, coalesce concurrent refreshes under one lock, and deny if key remains missing or refresh fails; no token-controlled key URLs |
| Local demo | Explicit `trusted-demo` mode, no Bearer fallback; reject deployed or non-loopback-effective exposure at startup and reject proxy/forwarded exposure per request |

**Entry-point resolution for the authorized dev/CI topology:** the image still listens on
container `0.0.0.0`, so Compose runs it in OIDC mode only. The local synthetic TLS issuer
and JWKS live on the Compose network without a published issuer port; the API host publish
is pinned to `127.0.0.1` and cannot be switched to a public address through `HOST_BIND_IP`.
The separately launched `lab.local_demo` binds its own process to `127.0.0.1` with proxy
headers disabled; it is not the Docker API entry point. A loopback host publish alone does
not isolate Docker peers. `httpx.ASGITransport` skips startup, so the negative tests exercise
both the explicit lifespan guard and request denial.

The original backend-only topology denied browser research. The approved
synthetic-only Compose topology now uses a one-time PKCE code, a same-origin
authorization proxy and allowlisted REST Bearer forwarding; the internal
`/token` test fixture remains private. This does not establish a deployed
browser login or authorize a real issuer.

## Approved synthetic-only client policy

Khoa approved the same-origin proxy approach for the synthetic-only browser
flow after the 09:48 ICT mockup approval. It does not approve a real provider,
credentials, or public deployment. The internal `https://synthetic-issuer:8443`
authority remains unreachable from the browser; the existing `/token` test
fixture must never be exposed to it.

| Boundary | Exact local policy |
| --- | --- |
| Client and scope | Public client `synthetic-research-web`; `response_type=code`, `code_challenge_method=S256`, exact `research:access` scope; no client secret or refresh token. |
| Browser origin and callback | Compose web at `http://127.0.0.1:4173`; exact callback `http://127.0.0.1:4173/auth/callback`. No wildcard, localhost alias, or non-loopback callback. |
| Issuer endpoints | The web server routes only `GET /auth/authorize` and `POST /auth/token` through its same-origin proxy to the private issuer's matching code endpoints; never proxy `/token`, JWKS, arbitrary paths or browser-provided upstream URLs. The fixture issues single-use, short-lived codes bound to the exact client, callback and S256 challenge; it requests no passwords. |
| Redirect state | Generate unpredictable state and PKCE verifier in the browser. Keep only these pending redirect values in `sessionStorage` until callback, validate state and callback origin before exchange, then remove them. Never put an access token in storage, URL, cookie, log, or WebSocket handshake. |
| Session | Retain the returned access token and signed expiry only in memory. A page reload, logout, expiry or failed verification clears the session and denies protected research until a new sign-in. No anonymous or trusted-demo fallback. |
| Deployment | Synthetic authorization proxy and fixture are local dev/CI-only; the proxy rejects deployed mode and requires a loopback Host with a same-origin token request on its fixed routes. The issuer accepts only the exact `127.0.0.1:4173` callback. The API independently refuses a synthetic issuer in deployed mode. Never publish the fixture port or web entry publicly. Existing demo and CI flows must remain independently testable. |

The web proxy may forward a supplied `Authorization: Bearer` header only to its
existing allowlisted REST API routes and must reject malformed, duplicated or
oversized headers and foreign origins. It must not forward cookies or browser
authorization to WebSocket upgrades. The API remains responsible for signature,
issuer, audience, expiry and scope verification.

The web image defaults to `VITE_SYNTHETIC_AUTH=false`; the dev/CI Compose build
alone sets it to `true`. Its server reads the exact internal
`SYNTHETIC_ISSUER_ORIGIN=https://synthetic-issuer:8443`, trusts only the
disposable local certificate, rejects a deployed synthetic authorization
process, and publishes its web port on `127.0.0.1` only. The backend's
`LAB_DEPLOYED` startup guard also rejects this issuer. This policy does not
make the synthetic issuer eligible for any deployment or public ingress.

## Synthetic test and rollout contract

- Use only generated local asymmetric test keys and a local issuer/JWKS fixture. No real IdP,
  registration, production credentials, paid call or external network dependency in tests.
- Fail-before/pass-after cases cover missing Bearer, wrong issuer/audience/algorithm/scope/type,
  expired/not-yet-valid/oversized tokens, unknown or rotated key, JWKS outage and changed email
  with unchanged `(iss, sub)`. Reject before a private read or submitted job.
- Test effective host/proxy exposure, loopback/deployment guard and denial without fallback. Do not expose the demo to a public
  listener. #100 owner authorization, WebSocket tickets and #48 public ingress are separate gates.
- Keep #99 tasks unchecked until their required exact-head `Analyze Code` checks pass and the
  issue records run URLs.

**Remaining review decision:** approve an actual issuer/client policy only when
available. Neither synthetic approval implies deployment permission.
