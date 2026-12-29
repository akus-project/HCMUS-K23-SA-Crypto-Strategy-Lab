# Design

## Context and reuse inventory

`backend/tests/integration/test_search_api.py`, `test_search_queue.py`, `test_leaderboard.py`, `test_database_foundation.py`, `backend/tests/unit/test_api.py`, `test_market_websocket.py`, `docs/architecture/refinement-verification.md`, `docs/architecture/security-v2-8.md` and `.github/workflows/analyze-code.yml` supply existing fixtures/gates. #82 owns research-compute evidence; #64 task 3.2 remains unchecked even though #64 is closed. #48 owns live Azure deployment, not this cross-user negative matrix.

## Goals / Non-Goals

**Goals:** Reproducible exact-revision negative evidence and independent security review before release readiness.

**Non-Goals:** Repeat #64's full course defense, change #48/#82 ownership, implement auth/projection/network in the verification issue, edit CI workflows.

## Decisions

- Run two-owner + legacy + each service-role matrix across REST list/detail/count/page/mutation, strategy references, trades/traces, rank revisions and WS reconnect. Exercise forged/expired JWT, PKCE/origin, ticket replay, receipt crash, noisy tenant, projection loss, grant denial, redaction and legacy rollback. Rejected: trusting only happy-path CI or diagram review.
- Record fixture identities, exact SHA, seven job URLs and independent reviewer of denied paths, plus explicit failed/omitted tests. Gate any multi-user ingress on this record and #48's separately approved deployment evidence; CI success alone is insufficient.
- Preserve #64's independent second-operator rehearsal as outstanding; do not close it through security test evidence.

## New surface, removal and evidence

Future test/evidence files only and a readiness report; no runtime dependency, API, schema, secret or deployment change within this change. Nothing removed except test-only temporary artifacts at closure. Required `Analyze Code / spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs` plus an independent negative-path review and #48 gate.

## Risks / Trade-offs

Non-representative fixtures → disclose test identity and unknowns, do not infer production safety. Incomplete #80/#81 → record untested transport/model role and block multi-user exposure rather than fabricate evidence.

## Migration Plan

Run only after five V2.8 prerequisites have passed their own evidence, with owner-controlled readiness disabled until a later public-release approval. A failed trial returns to private/loopback mode without erasing experiment/event data.
