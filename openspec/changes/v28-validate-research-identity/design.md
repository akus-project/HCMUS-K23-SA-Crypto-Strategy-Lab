# Design

## Context and reuse inventory

`backend/src/lab/api.py` contains the REST routes and `/ws`; `backend/src/lab/config.py` owns environment validation, `backend/src/lab/observability.py` logs requests, `backend/tests/unit/test_api.py` tests the API and `web/src/App.tsx` owns client requests. The deployed demo has no principal. [ADR-010](../../../docs/architecture/adr/010-multi-user-security-proposal.md) selects external OIDC; [security target](../../../docs/architecture/security-v2-8.md) lists failure modes. The endpoint/data inventory is in [the V2.8 sequence](../../../docs/architecture/v2-8-security-plan.md); do not re-invent routes during implementation.

## Goals / Non-Goals

**Goals:** One immutable identity `(issuer,subject)` per validated researcher; local-only trusted principal cannot reach public listeners.

**Non-Goals:** Ownership queries (#next change), new issuer, accounts, a session backend or browser login UI without new approval.

## Decisions

- Verify issuer, audience, allowed asymmetric algorithm, expiry/scope and key identity before resolving an opaque principal; bounded JWKS refresh fails closed on unknown keys. Reject self-issued/unsigned claims and email as owner. Rejected: bespoke password/identity service or trusting reverse-proxy headers, which shifts issuance and spoofing risk to this app.
- Browser uses authorization-code + PKCE and memory-only access token, with reauthentication after expiry; API accepts Bearer only. Rejected: ambient cookies/refresh persistence because they add CSRF/session storage. **Approval gate:** exact IdP, tenant, client registration, redirects/origins, scopes, key-rotation policy, token TTL and cost are separate pre-implementation decisions; do not create them during planning.
- Local demo uses an explicitly distinguished principal and startup guard refusing deployed/non-loopback bind. No browser auth screen is approved: `docs/design/approvals.md` approves only the existing Coinbase/v0.2 work. `x-ui-approval: pending`; a Figma-importable login mockup, tokens and approval record are required before any frontend implementation. Backend-only identity checks can be independently planned.

## New surface, removal and evidence

Future files: focused JWT verifier/principal mapping and negative auth tests near `api.py`, browser session adapter only after mockup; exact names/versions subject to design review. Dependency choice and configuration keys require explicit approval, not this PR. API behavior: protected REST Bearer validation; no new identity endpoint assumed. Replace anonymous research entry only in a future guarded multi-user mode; retain local loopback demo. `Analyze Code / unit`, `integration`, `web`, `lint`, `docs`.

## Risks / Trade-offs

Issuer/JWKS outage → deny fresh/unverifiable tokens, permit already verified tokens only until expiry; never fall back to demo identity. Browser XSS → strict origin/CSP and memory-only token, negative storage/redaction checks. Cookie convenience rejected to avoid ambient auth.

## Migration Plan

Approve issuer and UI separately, run fail-before JWT/loopback tests, introduce guarded validation before owner migration, then refuse public traffic until all later changes and #48 gate pass. Roll back to loopback-only private demo; never turn off verification on an exposed listener.
