# Implementation Tasks

This checklist decomposes the active change into three ordered workstreams. Check a task only
after its implementation and local verification evidence are reviewed and its required
Actions jobs pass. Keep this checklist and Issue #1's `## Implementation Checklist`
identical.

For each behavior task in workstream 3, write the acceptance/contract tests first and run
them to demonstrate the expected failure before implementing the behavior. Then make the
smallest implementation that passes; do not weaken or skip the tests.

## 0. Specification readiness

- [x] 0.1 Reconcile the course MVP, approved architecture, capability specs, ADRs, and implementation plan. Refs: course brief; proposal; all seven capability specs; design; ADR-001-007. Acceptance: every MVP capability maps to a specification, architecture reference, task, falsifiable acceptance outcome, and verification job; no contradictory Go implementation direction or unresolved PR2 blocker remains. Verify: OpenSpec change validation, documentation link check, and full diff review. Required Actions check: `CI / spec`.

## 1. Repository scaffold and engineering harness

- [x] 1.1 Create the approved Python/FastAPI and React/TypeScript/Vite modular-monolith skeleton with API and worker entrypoints, module boundaries, and base configuration. Refs: design decisions 1, 2, 11; `AGENTS.md`. Prerequisite: owner approval of the reconciled specification baseline. Acceptance: the API and worker start from their documented entrypoints; lint/type tools enforce inward dependencies and strategy purity without adding an unapproved service or runtime. Verify: startup smoke checks and import-boundary tests. Required Actions check: `CI / lint`, `CI / build`.
- [x] 1.2 Add local Docker Compose services for the API, worker, and PostgreSQL plus value-free environment example and secret exclusions. Refs: design decisions 1, 3, 4; deployment view. Depends on: 1.1. Acceptance: a clean Ubuntu/Docker setup reaches healthy API, worker, and database states using documented commands; no credential is committed. Verify: Compose startup, health/readiness checks, and clean-environment setup. Required Actions check: `CI / integration`.
- [x] 1.3 Establish documented local commands, database connection/migration tooling, and a minimal test fixture workflow without adding capability-specific tables or behavior. Refs: `AGENTS.md`; design decisions 2, 3, 12. Depends on: 1.1, 1.2. Acceptance: a contributor can run the documented formatting, static analysis, unit, integration, and build commands from Ubuntu/Docker; migration tooling reports current state on an empty database. Verify: execute each documented command on a clean environment. Required Actions check: `CI / docs`, `CI / integration`.

## 2. CI and automated quality gates

- [x] 2.1 Add pull-request Actions gates for OpenSpec validation and Python lint/type/import-boundary checks. Refs: design decisions 2, 12; `AGENTS.md`. Depends on: 1.1. Acceptance: `CI / spec` fails on an invalid OpenSpec change and `CI / lint` fails on a deliberate formatting, type, or forbidden-import defect. Verify: demonstrate each gate rejects a controlled defect, then restore it and confirm pass. Required Actions checks: `CI / spec`, `CI / lint`.
- [x] 2.2 Add unit, contract, and PostgreSQL-backed integration Actions jobs. Refs: all capability specs; design decisions 2, 3, 12. Depends on: 1.2. Acceptance: `CI / unit` and `CI / integration` execute the declared suites against deterministic fixtures and a real test database; each job fails for a controlled assertion or service failure. Verify: introduce and remove controlled failures and retain run URLs. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 2.3 Add backend image build, frontend production-build and runtime smoke, and documentation validation Actions jobs. Refs: realtime-dashboard; design decision 12; docs standards in `AGENTS.md`. Depends on: 1.1, 1.2. Acceptance: `CI / build`, `CI / web`, and `CI / docs` run on pull requests; the build job rejects backend-image and frontend-build defects, the web job rejects a failed health/HTTP smoke check, and docs rejects a broken link. Verify: demonstrate the local commands reject controlled defects, restore them, and confirm clean Actions runs. Required Actions checks: `CI / build`, `CI / web`, `CI / docs`.

## 3. Incremental business-feature implementation

- [x] 3.1 Implement historical candle retrieval, supported symbols/timeframes, and deterministic 1m aggregation. Refs: `market-data` requirements Historical candles, Candle aggregation, Supported market scope; ADR-004. Depends on: 1.2, 2.1, 2.2. Acceptance: inclusive start/end boundaries, missing-range rejection without partial data, unsupported request, complete/incomplete interval, missing-volume, and supported/out-of-scope pair scenarios pass with unique `(symbol, timeframe, open_time)` results; volume remains null if any source volume is missing. Verify: unit fixtures and Postgres integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.2 Implement live Binance ingestion, reconnect, gap recovery, idempotent writes, and per-symbol failure isolation. Refs: `market-data` requirements Live candle updates, Reconnect and gap recovery, Failure isolation; ADR-004; quality attributes Realtime and Reliability. Depends on: 3.1. Acceptance: replayed disconnects backfill missing closes without duplicate final candles, one symbol failure does not stop another, and a source close reaches subscribers within 5 seconds under normal operation. Verify: timestamped source-to-client and deterministic stream/reconnect integration tests. Required Actions check: `CI / integration`.
- [x] 3.3 Implement the approved four-chart dashboard, independent symbol/timeframe state, live updates, overlays, volume, trade selection, and stale/error states. Refs: all `realtime-dashboard` requirements; approved UI v0.2 in `docs/design/approvals.md`. Depends on: 3.1, 3.2, and UI approval gate. Acceptance: each of four charts can show a separate supported symbol/timeframe; changing one chart leaves the other three unchanged; overlays/trades require matching context; disconnect, invalid requests, and missing-volume data produce specified states. Verify: write frontend behavior tests before implementation, establishing the minimal reviewed test command in this task if absent, and run browser acceptance against the approved mockup; any material mockup change must be approved first. Required Actions checks: `CI / web`, `CI / build`.
- [x] 3.4 Implement pure strategy contracts, explicit registration, and the four approved built-in strategies. Refs: `strategy-engine` requirements Strategy contract, Strategy registration, Built-in strategies; ADR-003. Depends on: 1.1, 2.1, 2.2. Acceptance: context candle values are immutable snapshots; built-ins return HOLD for invalid or insufficient inputs and use only their required windows; matching cached indicators are reused; registry exposes parameter schemas and rejects unknown, mistyped, or out-of-range values; registering a test strategy requires no engine change and strategy modules import no I/O or infrastructure. Verify: unit tests for contracts, cache, and schemas plus Import Linter boundary. Required Actions checks: `CI / unit`, `CI / lint`.
- [x] 3.5 Implement composite majority/weighted policies, tie-to-HOLD behavior, and immutable versioned definitions. Refs: `strategy-engine` requirements Composite strategies, Weighted combination, Versioned definitions; ADR-003. Depends on: 3.4. Acceptance: definitions persist object-valued parameter schemas/parameters and enforce required fields, enum values, and bounds; an existing local database volume can bootstrap `lab_migrator` and migrate without deleting data; `lab_migrator` owns the tables while runtime `lab_app` has SELECT/INSERT only and cannot update/delete/truncate definitions or alter schema objects; PostgreSQL enforces positive versions and unique name/version; persisted parameters instantiate; composites retain exact child versions and policy so an older parent resolves identically after a child revision; majority ties return HOLD and weighted decimal boundaries/cancellation are deterministic. Verify: composite unit tests and PostgreSQL persistence, replay, privilege, and constraint integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.6 Implement deterministic single-position long/short execution, next-open entries/exits, reversal, fees/slippage, and force-close at the final candle close. Refs: `backtesting` requirements Historical simulation, Single-position long and short, Execution assumptions, End-of-data position closure; ADR-006. Depends on: 3.1, 3.4. Acceptance: golden fixtures prove no pyramiding, correct reversals, per-side costs, and final close counted as a closed trade after exit costs. Verify: deterministic engine unit tests. Required Actions check: `CI / unit`.
- [x] 3.7 Implement strategy-independent metrics and reproducible experiment records, including dataset content hashes and no-trade outputs. Refs: `backtesting` requirements Performance metrics, Reproducible experiments, Evaluation separation; ADR-006. Depends on: 3.6. Acceptance: known trades yield the specified metrics; no-trade nulls are represented as specified; each experiment records symbol, timeframe, date range, dataset hash, strategy version, parameters, fees, slippage, seed, engine version, and code revision; identical inputs reproduce trades/metrics and changed candle content yields a new hash. Verify: golden tests and database integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.8 Implement seeded random candidate generation, duplicate suppression, and bounded search stop conditions. Refs: `strategy-search` requirements Candidate generation, Random search, Bounded run, Replaceable search method; strategy-engine. Depends on: 3.5, 3.7. Acceptance: same seed/space produces the same sequence, candidates combine at least two distinct eligible strategy identities, duplicate candidates are not retested, fewer than two eligible strategies and unbounded requests reject, and each configured stop condition terminates with a reason. Verify: deterministic unit tests and service integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.9 Implement durable search orchestration, fair bounded scheduling, candidate failure isolation, progress, pause/resume, and recovery. Refs: `strategy-search` requirements Progress reporting, Pause and resume, Candidate failure isolation, Fair job scheduling; ADR-002; approved backend pause, recovery, and traceability contract. Depends on: 1.2, 2.2, 3.8. Acceptance: pause stops new claims and is acknowledged after claims finish or expire, resume preserves progress without retesting committed candidates, expired claims cannot commit, failures are isolated, and other eligible job kinds receive dispatch opportunities. Verify: queue concurrency, restart/recovery, and fairness integration tests. Required Actions check: `CI / integration`.
- [x] 3.10 Implement context-scoped leaderboard scoring, tie-breaking, Top-K, metric sorting, null eligibility rules, and traceability response fields. Refs: all `leaderboard` requirements; resolved Null metric eligibility and sorting in rankings. Depends on: 3.7. Acceptance: contexts remain isolated, score/ties/Top-K/sort/null and re-ranking rules match the approved scenarios, invalid or failed experiments are excluded, and each row identifies its experiment, strategy version, parameters, and dataset. Verify: ranking unit tests and database integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.11 Implement leaderboard updates and experiment/strategy/dataset inspection in the UI. Refs: `leaderboard` requirements Live leaderboard updates, Entry traceability; `realtime-dashboard`; approved UI v0.2 and UI change gate. Depends on: 3.3, 3.7, 3.10. Acceptance: a completed experiment updates the view without reload and selecting an entry displays its experiment, version, parameters, and dataset. Verify: frontend tests and browser acceptance against approved UI. Required Actions checks: `CI / web`, `CI / integration`.
- [x] 3.12 Implement RSS collection, normalized storage, deduplication, and provider failure isolation. Refs: `news-sentiment` requirements News collection, Provider abstraction, Failure isolation; ADR-005; decision gate: Initial RSS source and content availability. Depends on: 1.2, 2.2; source/content decision resolved. Acceptance: selected feed items normalize to required fields, canonical duplicates collapse, and unavailable feed does not block charts or backtests. Verify: provider contract tests and integration tests using recorded fixtures. Required Actions check: `CI / integration`.
- [x] 3.13 Implement licensed pinned sentiment inference, signed score mapping, snapshots, distribution, and point-in-time provenance. Refs: `news-sentiment` requirements Sentiment classification, Sentiment snapshot, Sentiment distribution, Published-time ordering, Failure isolation; ADR-005; decision gates: Point-in-time sentiment inputs and provenance; Sentiment model license and packaged artifact. Depends on: 3.12; model/license and as-of rules resolved. Acceptance: labels, confidence, signed score, model/mapping identity, snapshot window, distribution, and historical as-of inputs match approved scenarios; inference failure leaves an item unclassified. Verify: fixed model-output unit fixtures and point-in-time/provider integration tests. Required Actions checks: `CI / unit`, `CI / integration`.
- [x] 3.14 Implement the sentiment strategy and approved UI display for news, snapshots, and distributions. Refs: `news-sentiment` requirement Sentiment strategy; `realtime-dashboard`; approved UI v0.2 and UI change gate. Depends on: 3.3, 3.13. Acceptance: threshold behavior returns BUY/SELL/HOLD as specified and the UI displays current snapshot/distribution without adding unapproved controls. Verify: strategy unit tests and frontend/browser acceptance. Required Actions checks: `CI / unit`, `CI / web`.
- [x] 3.15 Implement health/readiness, structured operational logs/metrics, deployment packaging, and run/rollback documentation. Refs: design decisions 1, 3, 4, 8, 12; deployment view; decision gate: Azure deployment topology. Depends on: 1.2, 2.1-2.3, relevant capability tasks; Azure-specific deployment waits for its approval gate. Acceptance: local demo services expose separate health/readiness, logs include request/job/experiment identifiers, bounded queues expose the specified metrics, and documented local startup/rollback is reproducible. Verify: local Compose operational checks, documentation validation, and deployment review. Required Actions checks: `CI / integration`, `CI / docs`.
> Issue #13 close-out (2026-12-19): PR #51 merged to main at `b296cbdc729888a9988cc0a7135177c5e013eae2`; post-merge run [50500979429](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50500979429) passed all seven required checks and both publish checks. Khoa explicitly accepted the local deployment verification and reports that an independent teammate reviewed and approved the work; this records Khoa's report, not a verified GitHub review record. Local Compose health/readiness and disposable rollback evidence are recorded in `docs/operations/local-runbook.md`. Azure topology and production deployment remain approval-gated; sentiment inference packaging and non-queue telemetry remain approved deferrals.

## Task-to-requirement coverage

### Issue #12 integration — 2026-12-18

The owner authorized the non-fast-forward merge of main and preservation of local fixes.
Merge commit `db2f2ad` incorporates main `4bb1b64`, including PR #37 overlays, PR #38
news/sentiment prerequisites, and PR #39's pure sentiment strategy. Chart conflicts were
reconciled with bounded live history, volume gaps, canceled-response protection, recorded
indicator gaps and executions, and preservation of an explicitly requested trace when its
trade is selected. The existing History details disclosure now starts collapsed at every
width so its evidence panel does not cover desktop candles; its regression failed before
this fix. The pre-merge regression backup stash remains available.

The remaining issue #12 work reads stored news and sentiment through the planned API routes,
with nullable pinned classifications, window counts and provenance, bounded article limits,
validated contexts, and explicit storage errors. The approved News workspace provides filters,
reader, snapshot/distribution evidence, Pipeline disclosure, and loading/error/retry states.
No provider fetch or inference runs in these reads. No dependency, lockfile, migration,
configuration, or CI workflow was changed by the local feature diff.

Tasks 3.12/3.13 are reconciled with issue #11 after reviewing the merged implementation,
its provider/model fixtures and point-in-time tests, the passing integrated local suite,
and PR #38's passing seven-check [Actions run 49212431843](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/49212431843)
on `c2752fa822758fe59fdea42037d8af5fa7742bbc`. PR #39's strategy head
`1f6b1c3ec5761c4873ea094bd5e87d40dc8d99bf` passed all seven checks in
[run 49214244531](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/49214244531).
The published UI/API implementation head `6dc1eab071b1eb8b4402455fc3e78345aeccff46`
in [PR #40](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/pull/40)
passed all seven checks in [CI run 50309057620](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50309057620).
This verifies tasks 3.3 (`CI / web`, `CI / build`), 3.11 (`CI / web`,
`CI / integration`), and 3.14 (`CI / unit`, `CI / web`) together with the source,
failing-first regressions, and browser evidence below. Their matching tracker rows are
complete. The CI unit job also passed the worker test that failed locally, and the
CI lint/security job passed. The owner authorized publication and merge; the resulting
tracker-only commit must pass its own checks before merge. The active OpenSpec change
is not archived and issue #12 stays open; task 3.15 remains outside this PR.

Local Ubuntu/WSL and Docker evidence uses the isolated `csl-issue12-verify-20261216`
Compose project and ignored disposable credentials; the older database volumes are preserved.
From the repository root:

- `docker compose -p csl-issue12-verify-20261216 build api worker migrate web` passed
  on 2026-12-16. After the final frontend disclosure fix, `docker compose -p
  csl-issue12-verify-20261216 build web` and `make COMPOSE="docker compose -p
  csl-issue12-verify-20261216" web docs` passed on 2026-12-18: ESLint, Prettier,
  TypeScript, all 80 frontend tests, Vite, serving smoke, and 83 Markdown files.
- `make COMPOSE="docker compose -p csl-issue12-verify-20261216" integration` passed
  on 2026-12-16: 71 tests, one optional real-data acceptance skipped. The two new
  PostgreSQL news tests verify HTTP reads, limits, ordering, cutoffs, null classification,
  pinned model identity, distributions, and invalid/empty windows.
- Ruff checks/formatting and Import Linter passed; mypy passed for 57 source files.
  `openspec validate bootstrap-crypto-strategy-lab --type change` and `git diff --check`
  passed. OpenSpec retains an existing Queue telemetry length warning.
- The integrated backend unit run on 2026-12-16 had 168 passes and one failure in the
  unchanged `test_worker_shutdown_kills_and_reaps_the_child_before_returning` child-readiness
  helper (`test_trace_worker.py`). Earlier pre-merge full runs hit that same helper.
  No test was weakened or skipped, and the failure remains an open verification gate.
- Trivy security verification could not finish on 2026-12-16: its database mirror timed
  out and the alternate GHCR database repository denied access. No clean security result
  is claimed for this diff. A fresh bounded `make security` attempt on 2026-12-18 also timed out.

Browser acceptance on 2026-12-16 against the production Docker build verified News counts, filtering and
reader agreement, unclassified content without invented numbers, Pipeline focus/Escape,
API-outage errors and retry recovery, and no page-width overflow at 1440x900, 1280x800,
768x1024, 390x844, and 320x240. Fixtures were explicitly synthetic local stored results;
this does not claim live model inference. Real market candles and the actual 90-day stored
trace were also exercised after reconciliation, including SMA overlays, dataset identity,
and retaining the trace when selecting its final stored execution. On 2026-12-18, the final production build also verified collapsed desktop history details, expansion/paging availability, and collapse without clearing the trace; no uncaught JavaScript errors were observed.

Earlier pinned-data acceptance passed separately with 25,920 candles, 26 immutable pages,
25,919 points, and dataset hash
`60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
The earlier leaderboard check observed one to two verified experiment records without reload.
A separate 90-day experiment POST blocked the existing API event loop; it was canceled by
restarting the isolated API. That unrelated endpoint limitation is not fixed by these reads.

- `market-data`: 3.1–3.2.
- `realtime-dashboard`: 3.3, 3.11, 3.14.
- `strategy-engine`: 3.4–3.5.
- `backtesting`: 3.6–3.7, with sentiment-aware replay in 3.13.
- `strategy-search`: 3.8–3.9.
- `leaderboard`: 3.10–3.11.
- `news-sentiment`: 3.12–3.14.
- Cross-cutting scaffold, harness, CI, operations: 1.1–1.3, 2.1–2.3, 3.15.

The capability spec scenarios remain the acceptance source. Task completion additionally
requires matching evidence in source, tests, local verification, and the named passing
Actions run; a checkbox alone is not evidence.

## PR2 local evidence and PR3 handoff

Verified on 2026-12-01 from Ubuntu 24.04 in WSL with Docker Engine 28.5.2 and Docker Compose
2.40.3. `make setup`, `make up`, `make status`, and `make validate` completed. Validation
reported OpenSpec change valid; Ruff and formatting checks passed; Import Linter kept the
kernel dependency contract; mypy reported no issues in 13 source files; unit tests passed
(8); PostgreSQL-backed integration tests passed (5); Docker builds for API, worker,
migrations, and web completed; frontend ESLint, Prettier, TypeScript, and Vite checks passed
inside the web image; local Markdown links validated in 68 files. Compose services reached
healthy state. Earlier in this PR2 work, stopping PostgreSQL caused API readiness to return
503 while liveness remained 200 and the worker database probe failed; restoring PostgreSQL
returned readiness to healthy.

Controlled negative probes were detected and then removed: Ruff unused import, mypy type
error, failing pytest assertion, invalid TypeScript assignment, broken local Markdown link,
and invalid OpenSpec requirement. PR2 did not include a GitHub Actions workflow, so these
local results alone did not satisfy the named checks. PR3 subsequently verifies tasks
0.1-2.3 with passing Actions jobs and recorded run evidence below; business tasks 3.1-3.15
remain unchecked.

PR3 defines `CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`, `CI / build`,
`CI / web`, and `CI / docs` using the documented local commands. Local PR3 verification on
2026-12-01 used a fresh Compose project and disposable database credentials: `make validate`
passed, including 8 unit and 5 PostgreSQL integration tests, image builds, web health/HTTP
smoke, and links in 69 Markdown files. OpenSpec 1.13.1 validation passed. `make security`
ran Trivy 0.76.2 and reported zero high/critical dependency findings and no detected secrets.
A generated ignored `.env` with disposable random passwords also passed the scan. A temporary
synthetic AWS key identifier caused `make security` to exit 1 with one critical secret
finding; the temporary file was removed. `actionlint` 1.7.12 passed against
`.github/workflows/ci.yml`. The first Actions run passed six jobs and exposed a Ruff cache
permission error on the runner-owned source mount. The second run passed Ruff after its cache
was moved to `/tmp`, then exposed the same restriction in Import Linter. The Makefile now
places both Ruff and Import Linter caches in `/tmp`. The PR3 Actions run passed all
seven jobs on 2026-12-01: [run 46566897072](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/46566897072). Local defect probes recorded above cover OpenSpec, Python lint/type, unit assertions, frontend type checking, broken links, and secret scanning. Additional controlled probes made `make build` fail on an invalid Dockerfile command and `make integration` fail on an injected assertion (with the five unaffected integration tests passing); both temporary defects were removed. After fixing the runner cache paths, these commands and the full suite passed locally. Tasks 0.1-2.3 are complete with their required Actions jobs and local evidence reviewed. Business implementation tasks 3.1-3.15 remain unchecked. The local command
mapping is `spec` → OpenSpec validation; `lint` → Python and web lint,
format, type, and import-boundary checks; `unit` → backend and documentation-checker unit
tests; `integration` → PostgreSQL-backed service tests; `build` → Docker images; `web` →
web image build plus HTTP smoke check; `docs` → Markdown link/anchor validation. Do not
mark any task complete from a checklist state alone.
