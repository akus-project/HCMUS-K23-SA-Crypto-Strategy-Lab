# Tasks

## 1. Packaged routes

- [ ] 1.1 Add failing same-origin tests for catalog, definition and experiment reads and writes. Extend the allowlist and verify query, JSON body, content type and validation response parity. Required checks — `Analyze Code / build`.
- [ ] 1.2 Add failing tests for search start, status, pause and resume. Forward those requests and verify one run ID persists through all actions. Required checks — `Analyze Code / build`.
- [ ] 1.3 Prove unsupported methods and near-match paths reach no upstream, preserve trace and socket routes, and verify upstream failure, timeout and abort behavior without retrying writes. Required checks — `Analyze Code / build`.

## 2. Packaged acceptance

- [ ] 2.1 Run the shipped web image against FastAPI and PostgreSQL. Record successful definition and experiment creation, 202 start, status and pause/resume through the web origin with preloaded data. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.2 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / build`, `Analyze Code / web`.

## Local review evidence — 2026-12-24

Base: `a551e1938538d732560abcdea1ac6dd14f36269e` (fetched `origin/main`,
after PR #69). Implementation branch: `fix/61-packaged-research-routes`, in
an isolated worktree. The original checkout and `main` were not advanced.
Tested implementation source commit: `3f0794d` (the fourth commit records evidence only).
No push, pull request, merge, workflow change, dependency change, UI change,
model invocation or cloud expenditure is part of this work.

### Reproduction and failure-first coverage

Ran the actual `createWebServer` against a loopback HTTP responder returning
204. Before the fix:

| Method | Path | Packaged status | Vite development proxy |
| --- | --- | --- | --- |
| GET | `/api/strategies` | 404 | 204 |
| GET | `/api/strategy-definitions` | 404 | 204 |
| POST | `/api/strategy-definitions` | 405 | 204 |
| GET | `/api/experiments` | 404 | 204 |
| POST | `/api/experiments` | 405 | 204 |
| POST | `/api/search-runs` | 405 | 204 |
| GET | `/api/search-runs/11111111-1111-4111-8111-111111111142` | 404 | 204 |
| POST | `/api/search-runs/11111111-1111-4111-8111-111111111142/pause` | 405 | 204 |
| POST | `/api/search-runs/11111111-1111-4111-8111-111111111142/resume` | 405 | 204 |

The Vite contrast used its existing `/api` prefix proxy with only the upstream
address redirected to that responder on an ephemeral loopback port. This is
routing evidence, not real backend or packaged acceptance evidence.

From `web/`:

- `npm ci --no-audit --no-fund` installed the lockfile without changing it.
- `npm test -- src/server.test.mjs`: baseline 14 passed. Eight added collection
  cases then failed with the expected 404/405; after collection routing and
  content-type forwarding, 22 passed.
- `npm test -- src/server.test.mjs -t 'search control|created run ID'`: all five
  selected cases failed with the expected 404/405 before search routing.
  `npm test -- src/server.test.mjs` then passed all 27 cases.
- `npx prettier --write server.mjs src/server.test.mjs` formatted only the
  changed files.
- `npm test -- src/server.test.mjs -t 'near-match'` caught a case-insensitive
  static-path match (`GET .../PAUSE` returned 405 instead of 404). Restricting
  case-insensitivity to hexadecimal UUID characters fixed it; an uppercase
  UUID forwarding case also passed.
- `npm test`: all 106 tests in 10 files passed after boundary/failure coverage.
- `npm run lint`, `npm run format:check`, `npm run typecheck` and
  `npm run build`: passed on Windows, Node 24.11.0 / npm 11.21.1.
- Root `openspec validate --specs --strict` and
  `openspec validate --changes --strict`: 8 specifications and 8 changes passed.

Boundary coverage asserts zero upstream calls for unsupported methods and
near-match paths; new run paths require a hyphenated hexadecimal UUID.
Transport coverage includes connection refusal, upstream reset, the existing
five-second deadline before/after headers, disconnect during upload and after
upload, and no automatic write retry. Existing trace reads/writes/pages and
WebSocket upgrade/disconnect tests remain enabled and passed.

### Ubuntu/Docker attempts

Used a Linux-filesystem validation copy at
`/home/tran-anh-khoa/csl-issue61-validation`, excluding `.git`, `.env`,
`node_modules`, `dist` and Python caches. This is a disposable validation copy,
not another development branch. Exported:

```sh
export COMPOSE_PROJECT_NAME=csl-issue61-validation HOST_BIND_IP=127.0.0.61
```

The existing project resources on loopback addresses 127.0.0.2–127.0.0.7 were
left alone. `make setup` generated new ignored local credentials only in the
validation copy; no existing credentials were read, changed or printed.
No worker service was started for routing acceptance.

- Initial `docker version` failed because the Desktop Linux engine pipe was
  missing. After the user's normal Desktop startup, `docker version` and
  `docker info` succeeded in the normal Windows context (engine 28.5.2).
  Ubuntu also reached that engine. No ACL, authentication, network or WSL
  settings were changed.
- `make setup` built the pinned validator and backend runtime images, but its
  intermediate web snapshot failed the frontend suite: 79 passed / 18 failed.
  Seventeen were five-second test timeouts; one was a Testing Library wait.
  Failures covered App (4), Backtest (1), ChartPanel.trace (3),
  ChartPanel.trade (2), Discovery (4), News (3), and the new same-run lifecycle
  test (1). This is a failed build, not packaged acceptance.
- `make unit`: 193 passed / 3 failed. Unchanged
  `tests/unit/test_trace_worker.py` tests
  `test_trace_deadline_force_kills_and_reaps_the_child_process_group`,
  `test_trace_lease_loss_kills_and_reaps_the_child_before_returning`, and
  `test_worker_shutdown_kills_and_reaps_the_child_before_returning` failed
  because their spawned child did not signal readiness within ten seconds.
  No assertion or deadline was relaxed.
- `docker compose --profile tools run --rm --no-deps validator
  /app/.venv/bin/ruff check --cache-dir /tmp/ruff-cache
  /workspace/backend/src /workspace/backend/sec_news /workspace/backend/tests
  /workspace/scripts`: passed. The first ad-hoc invocation omitted the
  documented writable cache option and failed with permission denied;
  the documented cache path resolved that invocation error.
- The equivalent validator `ruff format --check --cache-dir /tmp/ruff-cache`
  command passed (99 files); validator `mypy --cache-dir /tmp/mypy-cache
  /workspace/backend/src /workspace/backend/sec_news /workspace/scripts`
  passed (58 source files).
- `make docs`: 131 Markdown files validated.
- One `wsl -d Ubuntu-24.04 -- bash -lc ...` database-start attempt failed
  before Compose ran with `Wsl/Service/WSAETIMEDOUT`. Normal Windows Docker
  continued to respond; a later normal Ubuntu invocation worked without
  restarting or reconfiguring anything.
- After syncing the reviewed proxy and tests into the validation copy,
  `docker compose up -d --no-build --wait --wait-timeout 90 db api` passed:
  isolated database/API healthy, bootstrap and migration completed.
- Current-source retry from the normal Windows context:
  `docker build --tag csl-issue61-validation-web --file web/Dockerfile web`.
  The Dockerfile's lint, formatting and type checks passed; its full test
  step failed (92 passed / 14 failed), so no runtime web image was produced.
  All 30 REST proxy tests passed, including this change's 22 added cases.
  No test timeout, assertion, worker count or build step was changed.
- Current-source Docker failures: App's theme toggle, News navigation,
  command dialog, stored-trade navigation and newest trace-page request;
  Backtest's definition/run/chart flow; ChartPanel.trace's indicator/warmup
  rendering; ChartPanel.trade's earlier refreshed snapshot; Discovery's
  inclusive range, loading announcement, refresh/sort and automatic rerank;
  News's stored article/provenance rendering; and the existing WebSocket
  no-handshake deadline test (7,868 ms against its 7,000 ms assertion).
- Read-only resource diagnostics:
  `docker stats --no-stream --format '{{.Name}} CPU={{.CPUPerc}} MEM={{.MemUsage}}'`
  and `docker exec csl-issue61-validation-api-1 python -c
  "from pathlib import Path; import os; print(os.getloadavg());
  print(Path('/proc/pressure/cpu').read_text());
  print(Path('/proc/pressure/memory').read_text());
  print(Path('/sys/fs/cgroup/cpu.max').read_text());
  print(Path('/sys/fs/cgroup/memory.max').read_text())"`.
  Guest load was approximately 102/115/107 on eight CPUs; CPU pressure
  `some avg10=93.14`, `avg60=93.00`, `avg300=92.59`. Memory-pressure avg10
  was zero; container CPU/memory limits were `max`. Contention is supported
  by this snapshot, not asserted as the sole root cause.
- Independent integration command (started without Compose's automatic web
  dependency build to avoid a third image-build retry):
  `docker compose --profile tools run --rm --no-deps validator
  /app/.venv/bin/python -m pytest tests/integration -q -p no:cacheprovider`.
  It still runs the full integration suite, including its real web smoke
  assertion; this is not a passing `make integration` claim.
  Result: 97 passed / 3 failed / 1 skipped in 276.96 seconds. Failures:
  `test_database_foundation.py::test_web_service_serves_the_offline_dashboard`
  (no web service/image, so its hostname could not resolve);
  `test_trace_api.py::test_trace_child_database_stall_fails_readiness_while_liveness_stays_up`
  (worker incorrectly remained ready during the test's induced database
  stall); and
  `test_trace_api.py::test_worker_publishes_complete_immutable_trace_pages`
  (15-second wait expired). These backend tests were not modified.
- Final attempted Windows `npm test -- src/server.test.mjs` recheck exited
  1 after the Vitest start banner without a result summary; the following
  lint/format commands did not produce output. A final attempted Ubuntu
  `make docs` invocation also exited 1 without diagnostic output.
  Earlier full Windows suite/lint/build passes and the earlier 131-file
  Docker docs passes above are retained as dated observations, not
  represented as successful final reruns.
- A subsequent standalone diagnostic run,
  `npm test -- src/server.test.mjs --reporter=verbose`, passed all 36 proxy
  tests without changing source or test settings. Standalone Windows
  `npm run lint`, `npm run format:check`, `npm run typecheck` and
  `npm run build` also passed again.
- Final native `python scripts/check_docs.py --root .` validated 135 Markdown
  files. Root `git diff --check` and change validation passed.

### Packaged acceptance status

Not performed: a verified shipped web image, real definition/experiment
creation and search lifecycle through that image, browser acceptance, and
standalone experiment latency through the packaged origin. The API/database
being healthy and loopback proxy tests passing do not establish those claims.
`make build` / `make web` cannot be reported passing while the unchanged
Dockerfile's full-suite build step fails. No image was assembled by skipping
that step, copying a host build, or substituting a Vite development server.

Next action: after the owner resolves guest CPU contention, rerun the
documented `make setup`, `make build`, `make web` and `make integration` in the
same isolated validation copy, with the same project name and ignored local
credentials. Do not alter another stack or prune/reset Docker to do so.
Then preload five explicitly synthetic final BTCUSDT 1m candles at
2020-06-01 00:00–00:04 UTC (OHLC centered on 100, 110, 120, 90, 80; high/low
one unit above/below and volume 2), create MA (fast_window 1 / slow_window 2)
and RSI (period 2) definitions through `http://web:4173`, create/list/read a
short experiment, and start/pause/resume one search with those versions,
seed 42 and max_candidates 2. Match the returned run ID through all controls
and confirm 202 on start. Compare real 400/422 responses with direct FastAPI
only for validation parity, not as packaged success evidence.

### Review gates and residual risks

All task boxes intentionally remain unchecked: this local-only branch has no
required `Analyze Code / build`, `integration` or `web` Actions run. Issue #61
and this file were read with all five implementation boxes unchecked.

The existing deadline remains five seconds. A timeout can occur after a write
commits; inspect stored experiments/run state before manually resubmitting.
Once upstream headers have been sent, their status cannot be replaced by 504;
the existing response termination behavior is preserved, not redesigned.
The Vite `__dirname` deprecation warning and the production bundle size warning
remain outside this proxy-only scope.

The isolated validation copy, its ignored local `.env`, images and named
database volume are retained for resuming verification. Existing stacks and
volumes were not stopped or removed. Task-created temporary acceptance and
commit-message scripts were removed; neither is required by the implementation.
No independent model/reviewer was invoked under the user's no-model-calls rule.

### Read-only contention follow-up — 2026-12-24 (first snapshot 07:55:32 UTC)

No Docker gate was rerun: the conditional healthy-resource prerequisite was
not met. No service, container, volume, setting, permission or test was changed.

- Fresh guest load: 92.98 / 90.99 / 98.99 on eight CPUs; CPU pressure
  `some avg10=91.25`, `avg60=90.73`, `avg300=91.11`. A bounded
  `vmstat 1 2` sample showed 104 runnable processes, 75% user CPU, 21% system
  CPU and 5% idle. Memory-pressure avg10 was zero.
- `docker stats --no-stream` showed Desktop's largest sampled consumers as
  `csl-issues-13-queue-api-1` (47.00%),
  `csl-issues-9-13-queue-worker-1` (30.63%) and
  `csl-issues-9-13-worker-1` (19.94%). The #61 API/database were 0.42%/2.41%.
  Percentages use 100% for one CPU, not the entire eight-CPU guest.
- A bounded `/proc/*/stat` CPU-tick delta sample printed process names only.
  Top surviving sampled processes were `python`: PID 377426 (45.50%,
  native container scope `a1a7a48da49c`), PID 378192 (39.60%,
  `6d45e03bb65c`), and PID 378140 (33.70%, `66761e583dd5`).
  Short-lived processes may exit between snapshots; this is not a complete
  attribution of every CPU cycle.
- `systemctl show docker --property=MainPID,ActiveState,SubState` confirmed
  an active Ubuntu-native `docker.service`, PID 419. Its visible processes
  occupy **76** distinct `/system.slice/docker-<id>.scope` cgroups.
  The sampled native IDs are absent from the normal Docker Desktop
  `docker ps --no-trunc --format '{{.ID}} {{.Names}}'` listing; Ubuntu's
  normal Docker CLI currently returns that same Desktop listing.
  Native process names include `python`, `uvicorn`, `dockerd`, `containerd`
  and short-lived `runc` processes. No command lines, environment values,
  credentials or container configuration bodies were collected.
- Fresh Windows process performance counters showed `vmmemwsl` at 438.01%
  and `com.docker.backend` at 74.52% (again, one CPU = 100%). Earlier
  `Get-Process CPU` values are cumulative seconds, not current utilization.

Owner action requiring explicit approval: first confirm that the Ubuntu-native
engine's workloads are unused. If all are disposable for this verification
window, an owner can approve a **graceful stop**, not disable/reset/delete:
`wsl -d Ubuntu-24.04 -- sudo systemctl stop docker.service docker.socket`.
This affects the native engine and potentially all 76 visible native container
scopes, including the sampled IDs above; running jobs can be interrupted.
It does not delete their volumes. It is intentionally not executed here.
If any workload must remain live, inventory that native engine's names/endpoint
first and approve only selected container stops instead. Do not stop Desktop's
listed stacks merely because its CLI cannot see the native workloads.

With later push/PR approval, existing Analyze Code jobs can independently run
`spec`, `lint` (including types/security), `unit`, `integration`, `build`,
`web` and `docs` on a clean GitHub runner. The image build includes the proxy
tests and full frontend suite. Existing `web`/integration smoke coverage does
not replace the issue's real same-origin definition/experiment/search
acceptance record; that gate remains open until explicitly demonstrated.
