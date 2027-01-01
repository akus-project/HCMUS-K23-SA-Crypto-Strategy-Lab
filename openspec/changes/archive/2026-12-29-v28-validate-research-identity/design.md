# Design

## Context and reuse inventory

`backend/src/lab/api.py` contains the REST routes and `/ws`; `backend/src/lab/config.py` owns environment validation, `backend/src/lab/observability.py` logs requests, `backend/tests/unit/test_api.py` tests the API and `web/src/App.tsx` owns client requests. The deployed demo has no principal. [ADR-010](../../../../docs/architecture/adr/010-multi-user-security-proposal.md) selects external OIDC; [security target](../../../../docs/architecture/security-v2-8.md) lists failure modes. The endpoint/data inventory is in [the V2.8 sequence](../../../../docs/architecture/v2-8-security-plan.md); do not re-invent routes during implementation.

## Goals / Non-Goals

**Goals:** One immutable identity `(issuer,subject)` per validated researcher; local-only trusted principal cannot reach public listeners.

**Non-Goals:** Ownership queries (#next change), new issuer, accounts, a session backend or browser login UI without new approval.

## Decisions

- Verify issuer, audience, allowed asymmetric algorithm, expiry/scope and key identity before resolving an opaque principal; bounded JWKS refresh fails closed on unknown keys. Reject self-issued/unsigned claims and email as owner. Rejected: bespoke password/identity service or trusting reverse-proxy headers, which shifts issuance and spoofing risk to this app.
- Browser uses authorization-code + PKCE and memory-only access token, with reauthentication after expiry; API accepts Bearer only. Rejected: ambient cookies/refresh persistence because they add CSRF/session storage. Khoa approved only the [synthetic client policy](../../../../docs/architecture/v2-8-issuer-client-policy-review.md) with a same-origin, loopback-only authorization proxy; exact real IdP, tenant, registration, redirects/origins and cost remain separate pre-deployment decisions.
- Local demo uses an explicitly distinguished principal and startup guard refusing deployed/non-loopback effective exposure, including proxy access. The [Figma-importable sign-in mockup](../../../../docs/design/mockups/v28-research-sign-in-review.html) in Coinbase Light/Dark uses the existing `web/src/style.css` tokens; Khoa approved this v0.2 mockup for synthetic-only browser implementation at 09:48 ICT on 2026-12-29 in [the approval record](../../../../docs/design/approvals.md). `x-ui-approval: approved` does not authorize real or deployed sign-in.

## New surface, removal and evidence

Backend files: `backend/src/lab/identity.py` verifies issuer-pinned tokens; `backend/src/lab/local_demo.py` is the separate loopback launcher; `scripts/synthetic_oidc_issuer.py` provides disposable TLS/JWKS test material. `backend/tests/conftest.py`, `backend/tests/unit/test_identity*.py`, `backend/tests/unit/test_synthetic_oidc_issuer.py`, and `backend/tests/integration/test_identity_boundary.py` provide synthetic and live-container coverage. Browser files: `web/src/syntheticAuth.ts` contains redirect state and memory-only tokens; `web/src/SyntheticSignIn.tsx` renders approved entry and error states; their adjacent tests cover callback, expiry, origin and logout; `web/server.mjs` keeps exact authorization paths separate from its existing REST proxy. `docker-compose.yml` runs the image only in OIDC mode and never exposes the issuer port. Khoa approved the backend `PyJWT[crypto]` and issuer-neutral configuration at 07:07 ICT; exact pins, keys and bounds are recorded in [the backend policy](../../../../docs/architecture/v2-8-issuer-client-policy-review.md) before runtime edits. API behavior: protected REST Bearer validation; no new identity endpoint assumed. The synthetic Compose build replaces the anonymous research entry with sign-in; non-synthetic builds retain the earlier dashboard for the separately guarded local demo. The approved browser addition is a synthetic-only client session adapter, two exact web authorization proxy paths, one-time private fixture code endpoints, and allowlisted REST Bearer forwarding; no real issuer registration or generic identity endpoint. The Docker image binds container `0.0.0.0`, which is not an effectively loopback-only demo even with a loopback host publish; never enable trusted demo on that entry point. `Analyze Code / unit`, `integration`, `web`, `lint`, `docs`.

## Risks / Trade-offs

Issuer/JWKS outage → deny fresh/unverifiable tokens, permit already verified tokens only until expiry; never fall back to demo identity. Browser XSS → strict origin/CSP and memory-only token, negative storage/redaction checks. Cookie convenience rejected to avoid ambient auth.

## Migration Plan

Approve issuer and UI separately, run fail-before JWT/loopback tests, introduce guarded validation before owner migration, then refuse public traffic until all later changes and #48 gate pass. Roll back to loopback-only private demo; never turn off verification on an exposed listener.
