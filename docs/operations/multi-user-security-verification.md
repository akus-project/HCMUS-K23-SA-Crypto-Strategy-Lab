# Issue #104 multi-user security gate verification

Status: **public multi-user enablement remains denied (fail-closed).** This report records negative-path
evidence for the V2.8 identity, ownership, admission, ranking and WebSocket slices, and links the
#103 workload-role, transport-policy, secret-rotation and redaction controls recorded in
[service isolation](service-isolation.md). The implementation and its CI checks are recorded on
`main`; the gate still lacks an independent negative-path review and the separately owned #48 live
deployment evidence. This report is not a public-release authorization, not an independent review,
and not live Azure deployment evidence.

## Decision

The release gate evaluates all of the following on one recorded revision:

- identity verification (#99) and complete legacy quarantine (#100), bounded admission (#101) and
  private result delivery (#102);
- workload separation, network/TLS policy and scoped secret delivery (#103);
- negative matrix, independent negative-path review, all seven named `Analyze Code` jobs, and the
  separately owned `#48` live deployment gate;
- `#64` task 3.2's independent second-operator full-defense rehearsal, which remains **unchecked**
  despite `#64` being closed.

At the verified revision the gate reports **denied** because:

1. No independent negative-path review has been recorded against this exact head (#104 task 1.3).
2. `#48`'s live Azure security/deployment gate is pending and separately owned. The Helm charts and
   `deploy-azure.yml` still carry the legacy shared-role secret keys, and the last recorded
   `Deploy to Azure` run stopped at `Login to Azure` because the Azure credentials, resource-group
   and AKS-cluster values are not configured. This report authorizes no public endpoint.
3. `#80` Redis Streams relay and its broker ACL/cutover are not implemented; the #103 role and
   transport controls cover the PostgreSQL workloads and optional model endpoint that exist here,
   and do not claim broker evidence.
4. `#64` task 3.2's independent second-operator full-defense rehearsal remains **unchecked**
   despite `#64` being closed; this report or its review does not satisfy that rehearsal.

The seven named `Analyze Code` jobs did pass on one exact head (see
[Exact-head Actions verification](#exact-head-actions-verification)), and `#103`'s implementation is
merged and recorded in [service isolation](service-isolation.md); those facts remove the earlier
CI and #103 implementation gaps, not the gates above.

The trusted loopback demo (`LAB_AUTH_MODE=trusted-demo`) remains separate and rejects deployed,
proxied and non-loopback exposure; it is not an anonymous public mode.

## Revision and fixture identity

- Verified revision: `da0913d92e6af0cf494143d5a4a54a2798ccdbd8` (`main`, after the #103
  implementation merged as `606ce67e9a` and the #103 archive merged as `da0913d9`; includes
  #99-#103, #63 and #81; #80 is not merged).
- Exact-head Actions run: `53302886720` on `da0913d9`; results are in
  [Exact-head Actions verification](#exact-head-actions-verification).
- Earlier local evidence: recorded at base `49a5ea231df79dca3d04ce8039e8f697a76c032f` (`main` before
  #103) on local branch `test/104-verify-multi-user-security`. Environment: Ubuntu 24.04 WSL,
  disposable Docker Compose project on local PostgreSQL 18.1 at migration
  `0016_classification_jobs`, synthetic issuer, no real IdP or credentials. Those local numbers
  are kept as historical evidence and are not relabeled as exact-head results.
- Fixture principals:
  - OIDC test issuer `https://issuer.example.test`, subject `synthetic-researcher`, scoped
    `research:access`, audience `research-api`, RS256 `kid=synthetic-test`.
  - Foreign owner token: subject `another-synthetic-researcher` (or unique per-test
    `idempotency-owner-<uuid>` subjects), resolved to opaque `oidc:<sha256(issuer\0subject)>`.
  - Legacy/quarantined owner: `legacy:quarantine`; local demo principal: `demo:local-only`.
  - Database fixtures: random UUIDs, unique dataset windows and generated definitions; cleanup
    deletes test receipts, rate events, runs and candles where the schema allows. Strategy
    definition rows are immutable by trigger and intentionally retained like existing tests.

## Exact-head Actions verification

`Analyze Code` run [53302886720](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53302886720)
on `main` head `da0913d92e6af0cf494143d5a4a54a2798ccdbd8` (2027-01-02) completed successfully for
all seven named jobs:

| Job | Exact-head result |
| --- | --- |
| `Analyze Code / unit` | success — **402 passed** |
| `Analyze Code / integration` | success — **199 passed, 4 skipped** on PostgreSQL 18.1 at migration `0017_service_privileges` |
| `Analyze Code / web` | success — **145 frontend tests passed** (14 files), lint/format/typecheck and Vite build |
| `Analyze Code / build` | success — runtime images built; frontend tests and build passed |
| `Analyze Code / lint` | success — Ruff/format, Import Linter, typecheck and security checks; Trivy reported **0** vulnerabilities in `backend/uv.lock` and `web/package-lock.json` |
| `Analyze Code / spec` | success — **12 specs and 17 active changes** validated |
| `Analyze Code / docs` | success — local Markdown links validated in **225 files** |

Both `build-and-publish` image jobs also succeeded on this head. These job results are the required
exact-head checks; they do not replace the independent negative-path review or the #48 live gate.

## Denied-path matrix

The outcomes below are the local records from base `49a5ea2`; the same security, ownership and
isolation test modules are collected by the exact-head `unit` and `integration` jobs that passed
on `da0913d9`. The #103 workload-role, transport-policy, rotation/revocation and redaction trials are
recorded in [service isolation](service-isolation.md).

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

## Local check outcomes at 49a5ea2

These local commands were run with the pinned Docker Compose dev image in Ubuntu/WSL at base
`49a5ea2`, before #103 merged; no local test was weakened or skipped. They are retained as recorded
evidence and are superseded as gates by the exact-head Actions results above.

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
| Cross-role migration/API/search/projector/ML DB grant denial and restore | **Recorded** — implemented by #103 (PR #117, `606ce67e9a`) and trialed in `backend/tests/integration/test_service_isolation.py`; outcomes recorded in [service isolation](service-isolation.md) | #103 task 1.1 — evidenced on `da0913d9` |
| Edge TLS, approved origin/redirect, private-port denial for PG/Redis/model | **Recorded for existing surfaces** — #103 tests edge TLS/origin denial and PostgreSQL/optional model private-transport policy; Redis broker denial remains omitted pending #80; live #48 gate pending | #103 task 1.2; #80; #48 |
| Scoped secret delivery/rotation/revocation and role-scoped redaction of all credentials/tickets/PII | **Recorded** — #103 implements `*_FILE` secret delivery, credential rotation/revocation and log/structured-extra/exception redaction; outcomes in [service isolation](service-isolation.md) | #103 task 1.3 — evidenced on `da0913d9` |
| Redis Streams relay/projector ACL and #80 cutover parity/loss | **Omitted** — #80 is not implemented on this head | #80 |
| Separate model-role DB grant denial | **Recorded** — #103's `lab_model` role is denied unrelated tables and DDL in `test_service_isolation.py`; optional model endpoint private-transport policy is tested | #103 task 1.1 — evidenced on `da0913d9` |
| Independent negative-path review of this exact head | **Pending** — no reviewer verdict is recorded | #104 task 1.3, separate reviewer |
| Seven exact-head `Analyze Code` jobs (`spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs`) | **Passed** — run `53302886720` on `da0913d9`; all seven succeeded | #104 task 1.3 |
| `#48` live Azure deployment/security gate | **Pending**, separately owned; charts and workflow still use the legacy shared-role secret keys | #48 |
| `#64` second-operator full-defense rehearsal | **Outstanding**, task 3.2 remains unchecked | #64 |
| Local full integration run | **Failed locally at `49a5ea2`** (1 of 197; 192 passed, 4 skipped): `test_trace_child_database_stall_fails_readiness_while_liveness_stays_up` in unchanged worker-readiness code outside the #104 diff; retained and not hidden. The exact-head CI integration job passed (199 passed, 4 skipped); no new local full-suite run is claimed | #104 must not hide it; owner triage of the local-only failure remains |

No omitted or failed trial is reported as passing CI. Public multi-user ingress stays disabled
until every missing gate is evidenced on one revision and separately approved.
