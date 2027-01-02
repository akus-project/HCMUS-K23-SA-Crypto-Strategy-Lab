# Issue #104 multi-user security gate verification

Status: **public multi-user enablement remains denied (fail-closed).** This report records local
negative-path evidence for the V2.8 identity, ownership, admission, ranking and WebSocket slices.
It is not a public-release authorization, not an independent review, and not live Azure
deployment evidence. The later #103 local workload-role, transport-policy, secret-rotation and
redaction controls are recorded in [service isolation](service-isolation.md); they do not change
this report's exact-head, independent-review or #48 live-gate requirements.

## Decision

The release gate evaluates all of the following on one recorded revision:

- identity verification (#99) and complete legacy quarantine (#100), bounded admission (#101) and
  private result delivery (#102);
- workload separation, network/TLS policy and scoped secret delivery (#103);
- negative matrix, independent negative-path review, all seven named `Analyze Code` jobs, and the
  separately owned `#48` live deployment gate;
- `#64` task 3.2's independent second-operator full-defense rehearsal, which remains **unchecked**
  despite `#64` being closed.

At this revision the gate reports **denied** because:

1. `#103` is open and unimplemented. The local runtime still uses the shared `lab_app` database
   role for API, worker and projector, loopback-only HTTP edge, and local Compose environment
   values. Cross-role database/broker denial, public TLS/private-port denial, secret rotation and
   revocation, and role-scoped log/secret redaction are **omitted**, not passed.
2. No independent negative-path review has been recorded against an exact head.
3. The seven named `Analyze Code` jobs have not passed on one exact head containing this candidate
   change; only local focused/full checks are reported below.
4. `#48`'s live Azure security/deployment gate is pending and outside this change.
5. `#80` transport/projector ACLs and `#82` workload evidence are not complete. The `#81` model
   worker process exists on this base, but it still connects with the shared `lab_app` database role;
   separate workload-role denial remains blocked by `#103` and is not claimed here.

The trusted loopback demo (`LAB_AUTH_MODE=trusted-demo`) remains separate and rejects deployed,
proxied and non-loopback exposure; it is not an anonymous public mode.

## Revision and fixture identity

- Base revision: `49a5ea231df79dca3d04ce8039e8f697a76c032f` (`main`, including #99-#102, #63 and
  #81; #80 is not merged).
- Local candidate: changes under `test/104-verify-multi-user-security` on that base; final exact
  head and Actions run URLs are recorded only after commit/PR CI.
- Local environment: Ubuntu 24.04 WSL, Docker Compose project on disposable local PostgreSQL 18.1
  at migration `0016_classification_jobs`, synthetic issuer, no real IdP or credentials.
- Fixture principals:
  - OIDC test issuer `https://issuer.example.test`, subject `synthetic-researcher`, scoped
    `research:access`, audience `research-api`, RS256 `kid=synthetic-test`.
  - Foreign owner token: subject `another-synthetic-researcher` (or unique per-test
    `idempotency-owner-<uuid>` subjects), resolved to opaque `oidc:<sha256(issuer\0subject)>`.
  - Legacy/quarantined owner: `legacy:quarantine`; local demo principal: `demo:local-only`.
  - Database fixtures: random UUIDs, unique dataset windows and generated definitions; cleanup
    deletes test receipts, rate events, runs and candles where the schema allows. Strategy
    definition rows are immutable by trigger and intentionally retained like existing tests.

## Denied-path matrix

| Area | Denied path / trial | Observed local outcome | Evidence |
| --- | --- | --- | --- |
| Token | Missing bearer, cookie-only, invalid bearer | `401` before repository/database access | `backend/tests/integration/test_identity_boundary.py`, `backend/tests/unit/test_identity_api.py` |
| Token | Expired, wrong-key/tampered, `alg=none`, malformed token | `401 invalid access token`, database connect not reached | `backend/tests/unit/test_identity_api.py::test_expired_tampered_unsigned_and_malformed_tokens_deny_before_database` |
| Token/JWKS | Wrong issuer/audience/scope, future `nbf`, over-long lifetime, unknown/rotated `kid`, bounded refresh outage | `IdentityRejected`; known key remains usable; no unsigned/HS256 fallback | `backend/tests/unit/test_identity.py` |
| Demo guard | Non-loopback host/peer, forwarding headers, deployed flag, unverified launcher | `503` or startup `ConfigurationError`; synthetic issuer rejected when deployed | `backend/tests/unit/test_identity_api.py` |
| Browser PKCE | Single-use authorization code replay, direct `/token` route, unauthenticated proxy call, callback referrer/CSP headers | Replay `400`; direct token route `404`; proxy denies `401`; callback has `no-store`, `no-referrer` and strict CSP | `backend/tests/integration/test_identity_boundary.py` |
| REST ownership | Two owners with identical definition name/version; foreign/legacy definition list exclusion | Separate definitions/versions; foreign and legacy hidden | `backend/tests/integration/test_research_ownership.py::test_two_owners_can_use_identical_definition_name_and_version`, `test_same_context_definition_list_excludes_foreign_and_legacy` |
| REST references | Foreign/unknown definition version mutation, experiment strategy reference, search-run strategy reference | `404` indistinguishable from unknown; no accepted run | `backend/tests/integration/test_research_ownership.py` |
| REST runs | Foreign/unknown run detail, pause, resume; accepted run/job owner stamping | `404` identical for foreign/unknown; owner persisted and job matches run owner | `backend/tests/integration/test_research_ownership.py::test_accepted_search_and_job_keep_owner_and_foreign_ids_are_hidden` |
| REST experiments | Foreign/unknown detail, trades, trace status, trace page; experiment list scoping; legacy graph hidden from OIDC list/detail/trades/rank/reference; legacy list hidden outside loopback demo | `404` identical or list omission; OIDC sees empty legacy rank and cannot reference legacy definition; own list retains item; verified loopback demo can list/read quarantined legacy | `backend/tests/integration/test_research_ownership.py::test_foreign_experiment_trades_and_traces_are_indistinguishable_from_unknown`, `test_verified_loopback_demo_retains_legacy_definition_read`, `backend/tests/integration/test_security_verification.py::test_oidc_researcher_cannot_list_open_or_rank_legacy_quarantine_graph` |
| Worker lineage | Forged payload owner, mismatched experiment/outbox owner, cross-owner job FK | FK/`ValueError` rejection; persisted run owner wins | `backend/tests/integration/test_research_ownership.py` |
| Legacy attribution | Researcher role attempts attribution; shared/active graph; rollback after partial claim; immutable audit mutation | `PermissionError`/`ValueError`/`RuntimeError`; graph and hashes unchanged; audit append-only | `backend/tests/integration/test_research_ownership.py` |
| Rank | Two owners in one market context, visible and shadow rank/revision/count/watermark; unknown event version isolates owning context; projector restart | Rows and revisions isolated per owner; unrelated owner remains healthy; restart catches up from PostgreSQL | `backend/tests/integration/test_leaderboard.py` |
| WS ticket | Mint/consume/replay/expiry at repository and `/ws` endpoint; query-string credential; invalid origin; missing/malformed ticket; replay after valid handshake; expired ticket; reconnect with a fresh ticket | Rejected handshake (`403` pre-accept) or close `1008`/`4401`; single-use consumption; second handshake denied; fresh ticket required after disconnect | `backend/tests/integration/test_leaderboard.py::test_ws_ticket_mint_consume_and_replay_rejection`, `backend/tests/integration/test_security_verification.py::test_websocket_handshake_denies_query_origin_replay_expiry_and_foreign_owner`, `test_websocket_reconnect_requires_a_fresh_ticket_after_disconnect` |
| WS authorization | Anonymous/foreign leaderboard subscription, attempted `owner_id` override, shared candle privacy, per-owner socket limit | `forbidden`, shared candles contain no owner/ticket, per-owner cap enforced | `backend/tests/unit/test_market_websocket.py`, `backend/tests/unit/test_admission.py` |
| Admission | Concurrent same key/payload, post-commit retry, changed payload conflict, expired receipt, quota/rate/global limits, noisy-owner fairness, per-owner quota isolation at the API boundary | One run and one job at API boundary; `409` conflict/expiry; `429` with bounded `Retry-After`; noisy owner throttled while another owner's submission remains accepted; fair dispatch admits quiet owner | `backend/tests/integration/test_admission.py`, `backend/tests/integration/test_security_verification.py::test_search_idempotency_receipt_denies_duplicate_work_conflict_and_expiry`, `test_noisy_owner_quota_returns_429_without_blocking_another_owner` |
| Migration | Populated ownership downgrade and admission downgrade | Alembic downgrade refuses to discard lineage/receipts; row JSON and revision remain unchanged | `backend/tests/integration/test_database_foundation.py::test_populated_ownership_downgrade_preserves_lineage_and_payloads` |
| Logging | Rejected bearer token + WS ticket query | JSON request log omits bearer, ticket/query string; only bounded route/status fields logged | `backend/tests/unit/test_observability.py::test_rejected_authentication_log_omits_bearer_and_ticket_query` |

## Local check outcomes

Commands were run with the pinned Docker Compose dev image in Ubuntu/WSL; no local test was
weakened or skipped.

- `pytest tests/unit/test_identity_api.py tests/unit/test_observability.py -q`: **20 passed**.
- `pytest tests/integration/test_security_verification.py tests/integration/test_research_ownership.py -q`
  with the background Compose worker stopped, matching the integration harness: **32 passed**.
- `make spec`: **11 specs and 19 changes passed**.
- `make lint`: Ruff check and format across 149 files, both Import Linter contracts, and the web
  lint/format/typecheck/Vitest build passed.
- `make typecheck`: mypy passed on **83 source files**; the web build passed.
- `make unit`: **350 passed in 24.34 s**.
- `make docs`: local Markdown links validated in **223 files**.
- `docker compose build api worker migrate web synthetic-issuer`: all five images built.
- Clean disposable Compose project `csl104` on a fresh PostgreSQL 18.1 volume at migration `0016`,
  with the web/API published to isolated loopback ports, `make integration`:
  **192 passed, 4 skipped, 1 failed in 134.16 s**. The failure is in an unchanged test outside this
  change's diff and was **not** weakened, skipped or modified:
  `tests/integration/test_trace_api.py::test_trace_child_database_stall_fails_readiness_while_liveness_stays_up`
  (a child blocked on PostgreSQL still reports ready). This local failed full-suite gate is retained
  and is not reported as a passing CI check.

These local results do not replace the seven exact-head Actions jobs or independent review.

## Failed, omitted and blocked trials

| Trial | Outcome | Owner / next gate |
| --- | --- | --- |
| Cross-role migration/API/search/projector/ML DB grant denial and restore | **Omitted — blocked by #103**; shared runtime role still grants broad access | #103 task 1.1 |
| Edge TLS, approved origin/redirect, private-port denial for PG/Redis/model | **Omitted — blocked by #103** | #103 task 1.2 |
| Scoped secret delivery/rotation/revocation and role-scoped redaction of all credentials/tickets/PII | **Omitted — blocked by #103**; only existing API request-log redaction was trialed | #103 task 1.3 |
| Redis Streams relay/projector ACL and #80 cutover parity/loss | **Omitted — #80 not implemented** | #80 |
| Separate model-role DB grant denial | **Omitted - blocked by #103**; the #81 model worker exists on this base but still uses the shared `lab_app` database role | #103 task 1.1 |
| Independent negative-path review of this exact head | **Pending** | #104 task 1.3, separate reviewer |
| Seven exact-head `Analyze Code` jobs (`spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs`) | **Pending** | #104 task 1.3 |
| `#48` live Azure deployment/security gate | **Pending**, separately owned | #48 |
| `#64` second-operator full-defense rehearsal | **Outstanding**, task 3.2 remains unchecked | #64 |
| Local full integration run | **Failed locally** (1 of 197; 192 passed, 4 skipped): `test_trace_child_database_stall_fails_readiness_while_liveness_stays_up` in unchanged worker-readiness code outside this diff | #104 must not hide it; exact-head CI/owner triage required |

No omitted or failed trial is reported as passing CI. Public multi-user ingress stays disabled
until every missing gate is evidenced on one revision and separately approved.
