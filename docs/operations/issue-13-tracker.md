# Issue #13 operational gap tracker

This is an action-level supplement, not a replacement for canonical task 3.15 in OpenSpec
and GitHub issues #1/#13. Only verified work is marked complete; local verification, CI,
merge, and human approval are distinct. Update this tracker after each work item.

## 1. Trace queue metrics — merged

| Owner | Action | Status/evidence |
|---|---|---|
| Human | Approve outcome mapping, retry/age and retained-row semantics | Approved |
| Agent | Write failing PostgreSQL regressions; implement measured trace snapshot | Complete; 18 new RED-to-GREEN cases |
| Agent | Preserve fixed labels and verify duration boundaries, retries and mixed queues | Complete; 19 focused tests passed |
| Agent | Update spec/design/runbook; obtain independent review | Complete; no review findings |
| Human | Authorize three commits, one PR, and conditional merge | Approved |
| Agent | Publish, verify all seven CI checks, and merge | Complete: [PR #42](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/pull/42), [CI 50457961026](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50457961026), merge `fbad2f4` |

## 2. Worker responsiveness — merged; local task acceptance recorded

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Inspect idle, busy, database, trace/candidate and shutdown paths | Complete; see worker health plan |
| Human | Approve Unix-socket probe, 2s timeout, 20s freshness/stall limits and unchanged draining | Approved |
| Agent | Add failing state, socket and real worker regression tests | Complete; missing-worker and pre-implementation import RED recorded; PostgreSQL-backed socket ownership, stale-socket recovery, blocked trace-read, worker restart, and shutdown regressions verified failing-first. |
| Agent | Wire readiness to worker-owned evidence and liveness to its event loop | Implemented locally; liveness remains separate from readiness, active CPU work remains ready, and stale/unavailable database evidence fails readiness. |
| Agent | Verify idle/busy, stalled worker, DB failures, recovery, shutdown and API isolation | Focused verification passed locally: Task 1 worker/trace suite 21 passed; Task 2 shutdown/search/trace-termination suite 40 passed. SIGTERM during a blocked claim cancelled and rolled back the transaction; the queued job remained at attempts=0. Final post-merge checks are recorded below. |
| Agent | Update spec/design/runbook and run local checks/independent review | Requirements and runbook updated; Task 4 OpenSpec validation passed without warnings and docs links validated in 87 files. Local aggregate frontend timeouts are historical; the post-merge Actions run passed all required gates. |
| Human | Review changes and authorize publication | Publication authorized on 2026-12-19. Khoa subsequently accepted the local deployment verification and reports independent teammate approval; no GitHub review record is asserted here. Production/Azure deployment acceptance remains outside this local task. |
| Agent | Verify required CI and integrate only after authorization | Complete: PR #51 merged at `b296cbdc729888a9988cc0a7135177c5e013eae2`; post-merge Actions run [50500979429](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50500979429) passed `spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs`, and both publish checks. |

## 3. Logging coverage — merged

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Inventory serialized fields and parent/child correlation | Complete; formatter and worker, search, and trace call sites reviewed. |
| Agent | Propose approved fields, run-ID propagation and sensitive-data exclusions | Approved: retain the existing JSON envelope and add only fixed allowlisted `worker_id`, `job_class`, and `run_id`; search logs include run ID, trace logs omit it and use job/experiment correlation. Exclude raw DSNs, credentials, arbitrary extras, and payloads. No schema/dependency change. |
| Human | Approve logging contract | Approved |
| Agent | Add RED-to-GREEN tests for field retention and real child failure JSON | Complete; formatter, candidate completion, and real trace-child failure regressions failed before the changes and passed afterward. |
| Agent | Preserve approved fields and initialize trace-child logging/context | Complete locally. |
| Agent | Verify existing request/candidate logs, isolation, local gates and review | Focused suite passed: 20 tests in 59.31s; Ruff passed. PR #51 post-merge Actions checks passed. |
| Human | Approve publication/integration | Khoa authorized publication and reports independent teammate approval; no GitHub review record is asserted here. |

## 4. Full-demo sentiment packaging — approved deferral

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Recheck dependency manifests, model cache and actual worker execution path | Inventory complete: `backend/pyproject.toml` has no `torch`/`transformers`; `FinBertSentimentAnalyzer` lazy-loads both with `local_files_only=True`, and no production source instantiates either `FinBertSentimentAnalyzer` or `FixedSentimentAnalyzer`. `SentimentService` exists but has no production caller. Thus packaging alone will not enable the demo to classify news. |
| Agent | Propose reproducible pinned inference packaging and startup instructions | Approved decision: defer inference packaging until a production classification caller, model license, pinned runtime, and model artifact/footprint proposal are approved together. |
| Human | Approve dependency versions, model/license obligations and runtime integration | Approved deferral; no package/runtime integration authorized. |
| Agent | Implement approved packaging; verify real inference from a clean environment | Deferred; no production caller invokes the sentiment service or analyzer. |
| Agent | Record footprint, failures, provenance and verification evidence | Deferred with packaging. |
| Human | Review clean-demo acceptance and authorize publication/integration | Pending future caller and artifact proposal. |

## 5. Telemetry scope inconsistency — approved deferrals

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Map design decision 12 signals against observable metrics and tests | Inventory complete: `/metrics` measures retained queue/job counts, due-ready age, attempts, terminal job duration and candidate/infrastructure failures. Experiment rows provide completion timestamps but no duration exposition; WebSocket subscribers are tracked in an in-memory set; market ingest/reconnect/gap events and news/sentiment errors have no exported metric. No Prometheus client/collector dependency exists. |
| Agent | Propose explicit implement/defer decisions without adding a monitoring stack | Approved decision: queue/job metrics remain the only operational exposition in scope. Defer candle ingestion/reconnect/gap, experiment duration, news/sentiment, and WebSocket-client metrics pending a separate ownership, labels, and storage/exposition design. |
| Human | Approve remaining telemetry scope and any deferrals | Approved |
| Agent | Implement/test approved signals or record approved deferrals; reconcile artifacts | Deferrals recorded in the design, operations spec, and runbook; no additional telemetry dependency or endpoint added. |
| Human | Review acceptance and authorize publication/integration | The stated deferrals were approved and remain in force; no deferred signal or inference packaging is claimed implemented by task 3.15. |

## 6. Current rollback evidence — disposable rehearsal complete

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Identify current schema and supported code/schema rollback target | Complete; rehearsal baseline revision `fbad2f4053292caea387c2e91f0de9cb0db0ca54`, head `0010_news_sentiment`, downgrade target `0005_leaderboard`; no live/named database was targeted. |
| Agent | Propose disposable rehearsal, backup/restore steps and compatibility checks | Approved bounded scope: uniquely named disposable Compose project/database/volume only; no removal or downgrade of existing volumes. |
| Human | Approve rollback target and destructive operations limited to disposable data | Approved for the uniquely named disposable project only. |
| Agent | Rehearse rollback/recovery; verify retained data, jobs, readiness and metrics | Complete locally: custom-format backup was readable; downgrade to 0005 then full restore returned to 0010 head; seeded job/run/news/sentiment counts each one; API `/readyz` and `/metrics` returned 200; API and worker were healthy. |
| Agent | Record exact commands and evidence in the runbook | Complete in `docs/operations/local-runbook.md`; cleanup removed only the disposable project's containers, network, and volume. |
| Human | Review deployment/rollback acceptance | Khoa explicitly accepted the local deployment verification for task 3.15. This disposable rehearsal is not production rollback approval; Azure topology and production acceptance remain separately gated. |

## 7. Tracking and operational documentation — local acceptance recorded; issue close-out pending

| Owner | Action | Status/evidence |
|---|---|---|
| Agent | Maintain this seven-gap tracker with Agent/Human ownership after each work item | Complete for the local verification and close-out; current outcomes and remaining separate approvals are recorded below. |
| Agent | Reconcile issue #13's obsolete queue blocker with merged evidence | Complete; PR #42/CI superseded the historical queue blocker. Current PR #51 and acceptance evidence are recorded below. |
| Agent | Reconcile current README/development/deployment statements with source and decisions | Complete locally; current worker health behavior and deferred sentiment inference are reconciled across the README, architecture views, proposal summary, spec, design, and runbook. |
| Agent | Record final local gates and reconcile canonical task 3.15 | Historical local aggregate frontend timeouts are retained above. Post-merge run [50500979429](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50500979429) passed all nine checks on merge SHA `b296cbdc729888a9988cc0a7135177c5e013eae2`. The local Compose operational and disposable rollback evidence is in `docs/operations/local-runbook.md`; Khoa accepted this local verification and reports independent teammate approval (not independently verified as a GitHub review record). Task 3.15 is now checked in the canonical task file; the linked issue checklist is reconciled after the archive PR reaches main. |
| Human | Review deployment acceptance and remaining approval gates | Local acceptance recorded. Azure topology/production deployment remain approval-gated; sentiment inference packaging and non-queue telemetry remain approved deferrals. |
| Agent | Archive/close only after all canonical criteria and authorizations are satisfied | Archive is included in the close-out PR. Issue #13 will be closed only after the archive and synchronized tracker changes are on main; Issue #1 remains open by instruction. |
