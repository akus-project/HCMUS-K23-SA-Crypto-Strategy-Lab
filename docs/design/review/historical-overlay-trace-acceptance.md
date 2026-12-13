# Historical overlay trace acceptance

Acceptance run: 2026-12-13, fresh disposable Compose project
`issue12-trace-real-acceptance-final6-20261213`. Binance archives, checksum sidecars,
Compose overrides, logs, and memory samples stayed outside the repository under
`a local temporary directory`.

## Pinned dataset

| Month | Rows | Archive SHA-256 | Sidecar SHA-256 |
|---|---:|---|---|
| 2026-01 | 8,928 | `0b95c0dd7a22e374604527581a896930058e6d5426e55d34c9ec3e118a6b979e` | `d5eb0dc433867913386da2073911e07e9209671eba15afce7b5ba415835ab9e9` |
| 2026-02 | 8,064 | `329314be85423f40b4ddcc77bde1c78c71bd8a7ff5915f342bf972b949e71e34` | `30854fc775ea6ddef3888bd5226945a8f26ecd82b5618b99de6e459329e47123` |
| 2026-03 | 8,928 | `e4a615e1558cd80acff53593a4659d3addc933bdbed1149ed252b8588aaccb3c` | `57e4d9e1991c03cb7bcbb57ccce27eec2f87ac58ef2f243bec82b86f8569512f` |

The acceptance test verified sidecar contents and archive pins before reading the
CSVs. It validated 25,920 BTCUSDT/5m final candles from
`2026-01-01T00:00:00Z` through `2026-03-31T23:55:00Z`, exact 300-second spacing
with no gaps or duplicates, 299,999,999-microsecond close-time offsets, and positive
prices, valid OHLC ordering, and nonnegative volume.

Canonical dataset SHA-256: `60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
Database import readback exactly matched the pinned candles and canonical hash.

## Experiment and trace

The isolated database was empty for the acceptance range before import. The
observer-enabled moving-average experiment used strategy version 1, parameters
`fast_window=8, slow_window=21`, seed `120026`, and the imported snapshot. It was
created with `ExperimentRepository.add` after an observer-enabled engine simulation;
the normal experiment-creation API was intentionally not used. This exercises the
selected-trace API against real experiment inputs, but does **not** establish
90-day experiment-creation endpoint performance.

| Measurement | Result |
|---|---:|
| Experiment ID | `28826113-1e32-4e3b-bcba-8598058556ba` |
| Strategy ID / version | `97543214-2a65-41bd-bbea-6fb6a7cb774c` / 1 |
| Experiment simulation | 1.781 s |
| Experiment persistence | 1.332 s |
| Standalone engine replay | 3.062 s |
| POST enqueue to `available` | 20.056 s |
| First staging page | 12.729 s |
| Staging and publish | 7.327 s |
| Status polls | 112 |
| Pages / engine points | 26 / 25,919 |
| Page sizes | 25 × 1,024 candles, final page 320 |
| Final-candle point | None |

The real HTTP acceptance fetched all 26 pages and checked page identity, ordering,
immutability, round-trip candles and hash. The API request evidence was:

| Route | Requests / statuses | Response bytes | Sum of request time |
|---|---|---:|---:|
| `GET /api/experiments/{id}` | 1 × 200 | 786 | 0.165 s |
| `POST /api/experiments/{id}/trace` | 1 × 202 | 710 | 0.101 s |
| `GET /api/experiments/{id}/trace` | 111 × 202, 1 × 200 | 79,618 | 8.601 s |
| `GET /api/experiments/{id}/trace/pages/{page_index}` | 26 × 200 | 10,712,559 | 5.585 s |
| Immutability reread of one page | 1 × 200 | 421,996 | 0.282 s |

The slowest page request was 0.340 s. The trace artifact payload was 10,714,203
bytes; the trace relations occupied 2,146,304 bytes. PostgreSQL database size was
8,730,303 bytes before import, 13,235,903 bytes after import, and 17,872,575 bytes
after trace publication.

Worker peak memory was 180.90 MiB across 120 `docker stats --no-stream` samples at
approximately one-second intervals during the acceptance run. This is a sampled
container-memory peak, not a process-level profiler result.

## In-app browser checks

The real local app was opened at `http://localhost:14199` against the same
disposable database and worker.

- Selecting the completed experiment was explicit: no trace route was requested
  before “Build and view historical trace” was clicked. The build action sent only
  the experiment-specific POST; the matching BTCUSDT/5m chart then requested pages
  24 and 25.
- The first viewport loaded 1,344 newest candles, from
  `2026-03-27 08:00 UTC` to `2026-03-31 23:55 UTC`, while the complete manifest
  remained `2026-01-01 00:00 UTC` to `2026-03-31 23:55 UTC`. The two page requests
  took 0.727 s and 0.701 s in parallel. An in-page mutation observer measured
  1.142 s from the explicit click to the trace window appearing.
- Changing the selected chart to BTCUSDT/15m displayed “Context mismatch” and made
  no additional trace-page requests. Restoring BTCUSDT/5m restored the trace.
- Loading older pages reached page 0 without gaps; the final loaded bounds matched
  the complete dataset bounds. The browser made successful page requests for all
  indices 0–25. A measured full-range traversal took 13.218 s from the first older
  page click through the final bounds update and two animation frames; per-page
  click-to-render times ranged from 0.295 s to 1.239 s. The traversal used the
  app’s rendered navigation buttons and actual same-origin API responses.
- While history was selected, the matching chart showed historical data separately
  from the live quote; the other three charts continued to show their live feeds.
  “Clear trace” removed the historical window and returned all four charts to their
  live-feed state.
- For cancellation coverage, a temporary in-page fetch wrapper delayed both newest
  page responses for eight seconds. Changing the chart context aborted both
  requests; neither reached the API, and the stale pages did not appear.
- For error-state coverage, the API container in the disposable project was
  stopped briefly. The trace POST returned HTTP 502 through the same-origin proxy
  and the chart displayed “Trace request failed”. Restarting the API restored the
  WebSocket feed; clearing the trace returned the chart to live mode.

Chromium `performance.memory.usedJSHeapSize`, sampled every 250 ms across the
browser acceptance sequence (1,496 samples), peaked at 170,515,173 bytes
(162.6 MiB). This is sampled JavaScript heap usage, not total renderer-process
resident memory.

The disposable database contains only the pinned January–March snapshot, while
the default live-history requests target the current date. Those candle-history
requests report the expected missing-range response; the live WebSocket feed
continued independently and remained connected.

## Commands and local validation

Real-data API acceptance:

```sh
docker compose -p issue12-trace-real-acceptance-final6-20261213 \
  --profile tools -f docker-compose.yml \
  -f /absolute/local/path/issue12-trace-acceptance-final6-compose.yml \
  run --rm --no-deps \
  -v /absolute/local/path/issue12-trace-acceptance:/fixture:ro \
  -e BINANCE_ARCHIVE_DIR=/fixture validator \
  /app/.venv/bin/python -m pytest tests/integration/test_binance_trace_acceptance.py \
  -q -s -p no:cacheprovider
```

Result: **1 passed in 49.17 s**.

Local validation used isolated disposable Compose projects. Under
`issue12-trace-validation-retry-20261213`:

- `make spec` passed.
- `make lint` and `make typecheck` passed after the worker health-check startup
  adjustment. Ruff checked 75 files, import-linter kept both contracts, and mypy
  reported no issues in 47 source files.
- `make security` passed. Trivy reported zero vulnerabilities for
  `backend/uv.lock` and `web/package-lock.json`, with no security findings.
- `make unit` passed: 122 tests.
- The complete integration suite passed: 55 passed, 1 skipped. It was run with
  `docker compose -p issue12-trace-validation-retry-20261213 ... --profile tools
  run --rm --no-deps validator /app/.venv/bin/python -m pytest
  tests/integration -q -p no:cacheprovider`, with the disposable project's
  background worker stopped. Worker integration tests launch their own subprocess,
  while leaving the service worker running can consume the jobs those tests claim
  directly. An earlier run overlapped the Trivy scan and timed out in the
  worker-publication test; the serial rerun passed without changing test timeouts.
- A separate fresh database, `trace_migration_check_20261213`, was created inside
  the disposable validation PostgreSQL instance. Alembic upgraded it to head,
  downgraded one revision, upgraded it again, and `alembic current` reported
  `0007_historical_trace (head)`.
- The chart viewport-preservation regression failed before the `ChartPanel` fix
  and passed afterward: prepending an older trace page preserves the visible range.
  The targeted Vitest result was 1 passed. The broader web lint, formatting,
  typecheck, 62 tests, and production build also passed in the validation run.
- The final `make build` passed. `make web` passed its smoke request at
  `http://127.0.0.1:14203`; `make docs` passed and checked 83 files.
- After the build, the real Compose worker started healthy; its `python -m
  lab.worker --check` health probe passed with the early database-only startup
  path.

No OpenSpec or GitHub issue checklists were changed. No Actions run or URL exists.
The four planned commit groups were committed locally; no push or PR was created.
Keep the task checkboxes unchanged until the required Actions run is available.
