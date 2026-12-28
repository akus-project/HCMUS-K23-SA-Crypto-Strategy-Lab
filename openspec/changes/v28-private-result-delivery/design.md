# Design

## Context and reuse inventory

`backend/src/lab/leaderboard/shadow.py`, `shadow_worker.py`, `persistence.py`, `backend/src/lab/search/result_events.py`, `backend/src/lab/platform/market_websocket.py`, `backend/src/lab/api.py`, `backend/tests/integration/test_leaderboard.py` and `backend/tests/unit/test_market_websocket.py` provide outbox, PG-only shadow and market subscriptions. `migrations/versions/0012_result_outbox_shadow.py` currently keys revisions only by market context. #80 separately owns Redis relay and single-writer cutover; this change depends on identity and ownership, not on Redis availability.

## Goals / Non-Goals

**Goals:** Private visible/shadow results, revisions and research hints; single-use WS handshake and owner checks.

**Non-Goals:** New rank formula, broker product, #80 cutover, client stale-screen implementation without approved mockup.

## Decisions

- Extend rank/revision identity with owner plus full market context; derive it from committed experiment ancestry, not untrusted event payload. Per-owner shadow parity and one-writer canary must hold before any visible cutover. Rejected: filter global rank only at API (rank/count/watermark leak) or let Redis authorize reads.
- A validated REST request mints one-use, short-lived, audience-bound ticket; consume at WS upgrade; verify origin, expiry and owner at subscribe/reconnect. Never put bearer/ticket in URL, logs, shared candle payload or broker pointer. Deny replay or foreign subscription. Rejected: JWT query string and unauthenticated subscribe.
- Shared candle updates remain context-only; owner-specific result/status hints trigger authorized REST refetch. The local demo remains a separate loopback path, not public anonymous WS.

## New surface, removal and evidence

Future ticket mint/consume API and internal storage, WS authorization and owner-indexed rank/revision migration require separate API/schema approval. No new dependency is selected; Redis remains #80's optional delivery dependency. Replace global private rank access in multi-user mode, not synchronous demo ranking until canary parity. `Analyze Code / integration`, `unit`, `web`, `lint`, `build`. Any browser login/stale presentation requires a new Figma-importable mockup recorded in `docs/design/approvals.md`; no approved V2.8 mockup/tokens exist and `x-ui-approval: pending`.

## Risks / Trade-offs

Ticket replay/clock skew → consume once and deny expired/unknown tickets before subscription. Mixed owner revisions → reject/reconcile, never return another owner's watermark. Projector outage → committed experiment access continues; #80 repair remains separate.

## Migration Plan

After owner graph verification, backfill private contexts without invented events; compare two-owner/legacy rank parity on a snapshot. Fence old writer before any owner cohort canary, retain private old lookup and rollback routing, never expose global rank. #80 transport cutover must not overwrite owner identity.
