# Historical preparation slice: local evidence

## Status

Tasks 1.1–1.3 only, based on `55dd3efed21b849b8b4a29f53063c605f14ec2ec`,
branch `feat/62-historical-preparation`. Trials below ran on 24 December 2026.
The approved task 1.3 optimization resolves the normal full-range request blocker;
this is local review evidence, **not a passing release or completed issue**.
No task checkboxes, GitHub issue, PR or remote branch were changed. Required
Actions checks remain pending; all 2.x work is excluded.

Implementation commits:

- `4c748eeb104f929f3d2c83ce71e94c0a81dd3cf4` — shared archive validation.
- `b06bd3747618e9993ee850328ce22db5be0c0547` — transactional preparation and
  real-entry-point tests, including default quality-gate coverage.
- `1a6eaacdc2512fff5d6293ff773ac8947c2f05b7` — approved prefix optimization and
  guarded replay compatibility.

A fourth documentation-only commit records this runbook/design/evidence. Its
final Git SHA is recorded in the external final-verification manifest, avoiding
a self-referential commit hash. Runtime source bytes match the package revision
below; no source changed while converting the tested work into these commits.

Fetched main contains merged PR #70 at the baseline SHA. Its PR checks passed, but the
[merged-main run](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51572868210)
failed `integration` at
`test_trace_child_database_stall_fails_readiness_while_liveness_stays_up`
(99 passed, 1 failed, 1 skipped). The other six required jobs passed.
There were no open PRs or issue #62 comments at inspection; no unmerged backtest
branch commits were visible. The news branch touches separate files. Unpublished
teammate work cannot be inferred from GitHub.

## Data and isolation

- Created a previously absent `csl-issue62-preparation` Compose project and
  `csl-issue62-preparation_postgres-data` volume; bound only `127.0.0.62`.
  Disposable credentials and downloaded archives remained outside the repository.
- Used PostgreSQL 18.1 and Python 3.12.16 containers. Reused the existing pinned
  validator image for its locked tools, mounting this checkout's source/tests.
- Downloaded the exact Binance monthly spot archives and sidecars from the
  runbook source. All three archive and sidecar hashes match the
  [original acceptance pins](historical-overlay-trace-acceptance.md#pinned-dataset).
- Both actual command invocations reported **25,920** final BTCUSDT/5m bars,
  exact consecutive January–March bounds, and canonical hash
  `60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
  Complete readback matched the source, not generated data.
- The first trial started the demo API before import. It populated recent live
  data, outside the historical range, and advanced the minute cursor during the
  trial. The strict cursor assertion failed; this is retained as a failed trial.
  With only this project's API stopped, two further imports preserved the existing
  BTCUSDT minute cursor exactly at `2026-12-24 12:41:00+00:00`.
- Session-private temporary candle tables prove conflict/readback rollback,
  idempotency, and rejection before any attempted insert. Synthetic values are
  test fixtures only, never substituted for the reference dataset.
- Other Docker stacks and databases, shared settings and #61 evidence were not
  modified. Only slice-owned services were started/stopped; its database/volume
  remain available for inspection.

## Verification

Exact expanded Docker arguments, outputs and input artifacts are retained locally
under `C:\Users\ADMIN\AppData\Local\Temp\opencode\issue62-*`.
`issue62-run.py` and `issue62-matrix.py` record commands, checkout HEAD, timing and
results. The matrix uses unchanged-main and candidate source snapshots in the
slice-owned `csl-issue62-source-snapshots` volume; a per-file SHA-256 manifest
identifies the uncommitted candidate. This is a machine-local evidence location,
not an independently hosted artifact.

| Trial | Result | Local evidence suffix |
|---|---|---|
| Failure-first command tests | 3 failures before command existed | `command-red.txt` |
| Failure-first transaction tests | 6 failures before importer existed | `import-red.txt` |
| New validation/transaction tests | 30 passed | `focused-green.txt` |
| Focused backtest, archive, preparation, storage regressions | 52 passed, 3 skipped | `focused-attached-result.txt`, `focused-attached-status.json` |
| Actual preparation command twice, stationary existing cursor | Passed | `imports-command.json`, `imports-result.txt` |
| Initial full unit suite | 215 passed, 3 failed | `unit-command.json`, `unit-result.txt` |
| Ruff lint/format, strict mypy including command, import contracts | Passed; 58 typed files, 2 contracts kept | `quality-command.json`, `quality-result.txt` |
| Local documentation links | Passed, 136 Markdown files | `docs-command.json`, `docs-result.txt` |
| `openspec validate --specs --strict` | 8 passed | `specs-strict.txt` |
| `openspec validate --changes --strict` | 8 passed | `changes-strict.txt` |

The focused skips are the two opt-in real preparation/request trials and the
preserved 90-day trace acceptance when `BINANCE_ARCHIVE_DIR` is absent. The real
preparation trial was run separately with that input present. The old 90-day
worker/trace acceptance was **not rerun** for this slice.

Full-unit failures are the existing trace-worker tests
`test_trace_deadline_force_kills_and_reaps_the_child_process_group`,
`test_trace_lease_loss_kills_and_reaps_the_child_before_returning`, and
`test_worker_shutdown_kills_and_reaps_the_child_before_returning`. Each child
failed to become ready within its unchanged ten-second startup bound. WSL had
8 CPUs, load 130.51 and CPU pressure avg10 89.20 at capacity inspection.
No timeout, assertion or test was relaxed.

## Initial normal request blocker (retained failed trials)

The actual running FastAPI entry point, not repository insertion, returned 201
for definition creation, 400 for the incomplete range extending to April 1, and
200 with persisted readback for January 1 (288 bars). Short experiment:
`2a0fc2f3-62ae-422c-8ae8-1800c39e450b`. The full-range POST timed out after
300 seconds; the database showed no lock wait, and no full experiment was stored.
See `issue62-requests-result.txt` and the slice API request logs.

A bounded alternative ran the unchanged API natively on Windows Python 3.12.10,
using the same PostgreSQL data and locked dependencies. Uvicorn used a Selector
event loop for psycopg's Windows async compatibility. This is **not** container
acceptance. It reproduced the same full-range timeout after 300 seconds.
Its successful short experiment was
`a7f0cb62-07d4-4e32-8558-6e4e2ea213c9`, pinned strategy
`f2bfefe5-5763-4faa-babd-3180e5371240` version 1, seed 42, and short hash
`4fc9ba738ccc48b78d0ce8aa3300ff2146532ad37a5de92bddb4ec9f985e66fb`.
See `issue62-native-requests-command.json`, `issue62-native-requests-result.txt`
and `issue62-native-api.txt`. That process was terminated afterward.

Inspection locates the repeated work in the ordinary `simulate` context path:
it copies each growing tuple, and `StrategyContext` reconstructs every candle
in that prefix. Observer-enabled trace runs instead use `_CandleHistoryView`.
The existing regression explicitly asserts tuple storage for ordinary runs.
Khoa subsequently approved reusing the existing view in ordinary simulation.
Only that constructor choice changed in the engine. No chart, execution,
ranking, strategy, timestamp, timeout or input-validation semantics changed.

## Approved optimization and request verification

- `issue62-prefix-red.txt`: 21 equivalence/prefix-sharing cases failed before
  optimization; the future-bar test already passed. The tuple-reference checks
  compare four built-ins, majority/weighted composites and deterministic reversal
  signals with three fee/slippage settings. All ordered trades, equity values,
  metrics, signals, indicator snapshots and positions agree exactly.
- `issue62-prefix-final-green-native.txt`: 41 focused tests passed, including
  immutable retained prefixes, index/slice bounds, no future-bar access, and
  archived/current trace equivalence. Linux snapshot runs also cover this suite.
- Original archived source pin `50fea…`, original replay fingerprint `1a100…`,
  `ENGINE_VERSION=1`, and the source hashing algorithms are unchanged. The exact
  main source revision `94cca…` and new replay fingerprint `1e299…` are admitted
  explicitly after equivalence verification; unknown provenance still fails
  closed. Main-revision replay had a failing test before this compatibility fix.
- Matched 25,920-bar Linux measurement: ordinary main simulation exceeded the
  unchanged **300-second** command limit (exit 124); optimized simulation took
  **4.3669s wall / 1.6777s CPU**. These are single bounded samples, not percentile
  claims. The existing main observer path took **7.3585s wall / 1.5817s CPU** and
  matched the optimized ordinary run's complete result hash:
  `3cda0603097a843460411144a5056f08cfacda0fb596688bf19e870f1cc5a90c`.
  See `issue62-benchmark-{baseline,candidate,baseline-observer}-*.{json,txt}`.

The final rebuilt API uses Python 3.12.16 and the unchanged normal HTTP endpoint,
not repository insertion or a no-op observer. Package source revision:
`217457ac4b7e2e40fca7a9c8cb59ff4553b7fe88629c452f7c29b00b152d6f0a`.
Replay fingerprint:
`1e2996d8efe3990b8138c4e7f1c2ec53aaa18b82a22598cc15c07a159e72a7ea`.

| Normal HTTP request | Status | Seconds | Experiment |
|---|---:|---:|---|
| Incomplete, through April 1 00:00 | 400 | 4.1962 | None; missing candle |
| January 1, 288 bars | 200 | 0.7672 | `e84ced07-69dd-4cb0-b507-e835f079fd8b` |
| Full, 25,920 bars | 200 | 16.2769 | `5da4ff83-306a-46c1-80b1-03cd878110e0` |
| Full repeat | 200 | 9.7391 | `f02e42c9-73be-4994-88ab-6fa648c0bddb` |

All use definition `133580ba-d6dc-4855-ba6b-ea627e956b8b` v1, MA 8/21,
seed 42, capital 10,000, fees 2bps and slippage 1bps. Persisted detail survives
reread; the two full requests have identical inputs, metrics and all 1,445 ordered
trades. Ordered HTTP trade JSON hash:
`4448a8f9a7830d721c59ebdcad9661d88dba099ed5d7ea1bd7b452759e74d3ef`.
Evidence: `issue62-candidate-requests-20261224T142448.{json,txt}`.

Direct API verification does **not** prove the packaged five-second proxy budget:
both full requests exceeded it on this contended host. That acceptance remains
explicitly in 2.x; the budget was not changed. The broad integration smoke used
a separate slice-owned actual packaged server with read-only copies of unchanged
#61 production assets, not Vite or mocks; this is not a shipped-image build pass.

## Broader checks, baseline comparison and remaining gates

Worker source, worker-health source, trace worker and original failing test files
are byte-identical to main (`issue62-unchanged-worker-comparison.json`).

| Linux snapshot trial | Observed result |
|---|---|
| Isolated baseline startup trio | 1 passed, 2 startup failures |
| Isolated candidate startup trio | 3 passed |
| Baseline full unit | 194 passed, 2 startup failures |
| Candidate full unit | 239 passed, 3 startup failures |
| Baseline/candidate isolated database-stall test | Both failed the unchanged 12s wait for a blocked child |
| Candidate full integration | 105 passed, 3 failed, 3 skipped |

Candidate integration failures:
`test_trace_child_database_stall_fails_readiness_while_liveness_stays_up`,
`test_worker_publishes_complete_immutable_trace_pages`, and
`test_shutdown_cancels_blocked_queue_claim_before_it_starts_a_job`.
These failures are retained, not suppressed. The first baseline/candidate pair
failed earlier than CI's readiness assertion, so it does not establish that the
CI readiness defect was fixed. The full candidate run did reproduce the CI
readiness assertion. Its trace request completed at `14:29:59.885946Z`, while the
worker logged startup at `14:30:06.908032Z` and shutdown at `14:30:25.158461Z`:
less than the 20-second database-phase freshness interval elapsed after worker
startup. The unchanged test observes *any* waiting lock on `candles`, not a
child-specific PID; the separately running API also ingests candles. This leaves
a timing/actor ambiguity in that readiness trial. It is not proof of a new
engine regression or a repaired worker. The publication test hit its existing
15-second deadline; the shutdown-claim trial had no worker-start log. No worker
code or timing protections were changed.
Raw worker logs and pytest temporary artifacts are retained in
`issue62-*-runtime.tar` plus extracted regular files; Windows symlink-copy errors
in earlier attempts were resolved by exporting tar and omitting only symlinks.

Ruff/mypy/import contracts passed on the optimized Linux source (103 formatted
files, 58 typed files, 2 contracts kept). The final native focused rerun passed
66 tests; lint/format passed for 105 files using the backend working directory,
and Linux-targeted mypy passed for 60 files including `sec_news` and the CLI.
An earlier native invocation from the repository root used different Ruff
discovery settings; those invocation failures were corrected without changing
unrelated files. Windows-targeted mypy separately reports five Unix-API type
errors in unchanged `worker_health.py` and `trace/worker.py`; it is not claimed
as a Windows backend typecheck pass.

Review found the command omitted from default
Makefile quality paths: it is now included, with a read-only Makefile mount in
the Compose validator. Three gate tests failed before the edits; the actual
Compose validator then passed all six command tests in 17.49s. No runtime service
or CI workflow configuration was changed. The independent review's final
confirmation attempt was unavailable due to its usage limit; the real entry-point
test is the retained verification, not a claimed reviewer reapproval.

During the final baseline integration comparison, Docker Desktop's Linux-engine
API became unavailable, returning HTTP 500 on `_ping` and volume operations.
The refreshed Linux quality/docs invocations could not start (exit 125), and
the additional baseline full integration comparison could not be established.
Earlier completed runs remain evidence; the daemon error is not a test pass or
a reason to weaken checks. No Docker/WSL restart, shared resource reset/prune or
unrelated workload stop was attempted. Final native docs and strict-spec checks
were rerun successfully without that daemon at implementation SHA
`1a6eaacdc2512fff5d6293ff773ac8947c2f05b7`: 66 focused tests in 4.47s, lint,
105-file format check, 60-file Linux-targeted mypy, both import contracts,
136-file documentation links, eight strict living specs, eight strict active
changes and `git diff --check`. Exact commands, timings and exit codes:
`issue62-final-local-checks.json`. These native checks supplement, not replace,
the retained Linux transaction and real HTTP trials.

The full 90-day trace acceptance remains skipped without its opt-in archive input;
it was not rerun as a worker trial. Fresh Actions checks, stable broader local
worker gates, and packaged UI/forced-exit acceptance remain unverified. Task
checkboxes therefore remain unchecked even though 1.1–1.3 behavior now has local
evidence.
