# Issue #64 PRE-V2 benchmark — partial, recorded-source baseline

**Status: incomplete for OpenSpec 2.7 and 2.8.** The trial ran on Docker Desktop's
Linux engine (8 visible CPUs, 8,184,819,712 bytes allocated), from base
`399ed24e982979cc660132ff149c8ed4f2cbb381` plus benchmark scripts,
tests and documentation in this PR. API image `sha256:47ac465382d31281cc5bb0cce1b17a21aa0b10e4b98832203f148b582e9b633f`,
worker `sha256:984330f9b67b90ca610d028d4ddf118de498165a31f3deed0328b2be52b4ee97`,
validator `sha256:7cba5112daa0cdba6309c300a8231cce7bf9da6c9073bb42e6f2b73c7e499370`.
These are *local* Linux images, not immutable registry references. The worktree
SHA at measurement was the merged base; record the PR head separately when CI runs.
The offline JSON's `image` field is the caller-supplied short label
`511ec3e4a325`, not an independently verified registry digest; the local
image inspection IDs above are separate environment metadata.
No live exchange or paid model was contacted.

## Reproduction and provenance

Use `scripts/pre-v2-compose.yaml` with the existing Compose file, on an isolated
project named `csl64-pre-v2-20261226`. The overlay removes all published ports,
uses `10.253.0.0/24`, suppresses worker news collection, and runs the **packaged
runtime API image** with `scripts/pre_v2_offline_api.py` replacing only the
Binance source at startup. The fixture source reads appended JSONL candles from
this project's private volume. The unmodified packaged worker performs the
normal PostgreSQL-queued simulate → evaluate → persist → synchronous rank work.
The existing web image/browser was not started; chart responsiveness here is
the packaged `/api/candles` read, **not** paint time in a browser.

PowerShell on the recorded Windows host (Docker runs Linux containers):

```powershell
$tmp = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-pre-v2-20261226'
New-Item -ItemType Directory -Force $tmp | Out-Null
$secrets = 1..3 | ForEach-Object {
  [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)).ToLowerInvariant()
}
@("DB_ADMIN_PASSWORD=$($secrets[0])", "DB_PASSWORD=$($secrets[1])",
  "DB_MIGRATION_PASSWORD=$($secrets[2])", "BENCHMARK_WORKER_CPUS=3",
  "BENCHMARK_WORKER_MEMORY=1536m") | Set-Content (Join-Path $tmp 'disposable.env')
$compose = @('-p', 'csl64-pre-v2-20261226', '--env-file',
  (Join-Path $tmp 'disposable.env'), '-f', 'docker-compose.yml',
  '-f', 'scripts/pre-v2-compose.yaml')
docker compose @compose up -d --build db api worker
docker compose @compose --profile tools build validator
docker compose @compose ps
docker compose @compose --profile tools run --rm --no-deps `
  --volume "${tmp}:/evidence" validator /app/.venv/bin/python `
  /workspace/scripts/pre_v2_search.py --candidates 11 --runs 1 `
  --trials 3 --deadline-seconds 90 --out /evidence/search-11-w1-one-run.json
```

Repeat the last command with `--runs 2` and `--deadline-seconds 120`, then
run each 100-candidate case with `--deadline-seconds 180`; use the
matching raw evidence filename. **Only this project's** `docker compose
@compose down --volumes` reset the disposable database before the three-worker
comparison. Set `BENCHMARK_WORKER_CPUS=1` and
`BENCHMARK_WORKER_MEMORY=512m` in the disposable env file, start with
`docker compose @compose up -d --scale worker=3 db api worker`, and repeat
the four scenarios. Worker limits sum to three CPUs and 1,536 MiB in *both*
variants; API has one CPU/512 MiB and the same PostgreSQL image. The
database was **not reset between repetitions within a variant**. This
progressively increases ranking-table size and invalidates a strong
equal-snapshot speedup claim. Other unrelated local stacks were left intact.

For the isolated 1,000 attempt, reset only the same project, return to
one worker, and run the search command with `--candidates 1000`,
`--deadline-seconds 120`, output `search-1000-w1-one-run.json`. The driver
requests pause on deadline and records the final counters; it never calls
incomplete work a success. Five valid parameter versions per four distinct
strategy identities yield 1,275 eligible combinations, including the 1,000
requested; smaller trials use three versions. Seed 42, BTCUSDT 1m, 120
synthetic final candles from 2026-01-01 00:00 UTC, equity 10,000, fees 2 bps,
slippage 1 bp. The dataset hash and each immutable strategy ID/version are
in the raw files; `definitions()` in `scripts/pre_v2_baseline.py` fixes the
version parameters. Three versions yield 243 combinations, enough for 100.
Source values are deterministic *synthetic fixture prices*, not Binance data.

The separate generator-only and trace commands used the pinned validator
image with `--network none --cpus 1 --memory 768m`, bind-mounting `backend/src`
read-only at `/workspace/backend/src`, `scripts` read-only at `/workspace/scripts`,
and `$tmp` at `/evidence`, with `PYTHONPATH=/workspace/backend/src`.
The exact offline invocations from the repository root are:

```powershell
$root = (Get-Location).Path
foreach ($mode in @('generator', 'trace')) {
  docker run --rm --cpus 1 --memory 768m --network none `
    -e PYTHONPATH=/workspace/backend/src -e BENCHMARK_IMAGE=511ec3e4a325 `
    -v "${root}/backend/src:/workspace/backend/src:ro" `
    -v "${root}/scripts:/workspace/scripts:ro" -v "${tmp}:/evidence" `
    csl64-pre-v2-20261226-validator /app/.venv/bin/python `
    /workspace/scripts/pre_v2_baseline.py $mode --out "/evidence/$mode.json"
}
```

The trace driver compares 120/720/1,440-candle `simulate` to the actual
provenance-verified `trace_experiment` with an in-memory pinned definition.
The trace call resolves, validates and re-simulates; its measured duration
therefore includes more than the plain simulation. Trade, equity, metrics
and signal parity are asserted; `tracemalloc` measures peak **Python-tracked
allocations**, *not* process peak RSS. A trial with just a signal callback
was discarded before this full-trace measurement.

Run the separate API and recorded-final probes using the same validator
invocation as the search command, substituting
`pre_v2_latency.py --out /evidence/latency-api-w1.json` and
`pre_v2_final_candle.py --out /evidence/latency-candle-w1.json`.
The API probe overlaps 40 chart reads, 40 rank reads and 40 standalone
`POST /api/experiments` requests in each loaded trial. The recorded-final
probe appends 1m finals to the isolated private volume, measures source
write → subscribed WebSocket receipt on one monotonic clock, and verifies
that 40 standalone requests remain active at receipt. Both use three
trials per idle/loaded scenario. These are fixture-source, local-network,
120-candle and already-populated-database timings, not Binance/network
or browser paint latencies.

## Samples and reconciliation

Durations below are raw trial seconds; throughput is the median of the
three per-trial **unique persisted experiments / end-to-end seconds**.
`one` is one search run; `two` means two simultaneously admitted independent
runs of the same candidate count. All eight completed scenarios have
three trials, zero failed candidate jobs, zero remaining candidate jobs,
and `requested = succeeded = unique`: 11/11, 22/22, 100/100 or 200/200
**per trial**, as applicable. Results were ranked synchronously.

| Candidates/run | Runs | Workers | Duration samples, s | Median unique/s |
|---:|---:|---:|---|---:|
| 11 | one | 1 | 6.130, 2.060, 2.163 | 5.087 |
| 11 | one | 3 | 10.485, 7.041, 5.750 | 1.562 |
| 11 | two | 1 | 8.131, 5.326, 5.256 | 4.131 |
| 11 | two | 3 | 3.517, 4.562, 3.361 | 6.255 |
| 100 | one | 1 | 23.479, 31.275, 37.066 | 3.197 |
| 100 | one | 3 | 26.962, 29.147, 33.332 | 3.431 |
| 100 | two | 1 | 85.877, 82.326, 103.011 | 2.329 |
| 100 | two | 3 | 52.310, 62.321, 80.831 | 3.209 |

The 1,000-candidate *attempt* was paused at its 120-second deadline:
**462 succeeded / 462 unique / 0 failed / 0 remaining queued or running,
538 never scheduled**, run state `paused`, elapsed 122.495 seconds
including pause/readback. This was **one incomplete trial**, not three
repetitions and not 1,000 completed backtests. The 10,000-generator-only
fixture returned 10,000 distinct seed-ordered candidates in
0.200781/0.214465/0.215867 seconds, median ~46,628 generated/s. None
were simulated, persisted or ranked. The generated list SHA-256 is
`8d3d68001715f050a37a142293ecf6dc1805b2a8788b77544f1efa57a3529806`.

Trace ranges 120/720/1,440 had three repetitions per variant; plain
durations (s) were `0.0408/0.0234/0.0235`,
`0.2357/0.1962/0.2394`, `0.5502/0.4195/0.3564`;
the full trace durations were `0.4295/0.3964/0.4656`,
`0.8348/0.7808/0.7813`, `1.2087/1.3786/1.6295`.
All pairs matched exact trade/equity/metrics hashes and ordered signal
values; raw per-trial peak Python allocation bytes and the fixture hashes
are in `trace.json`. Do **not** compare these allocation peaks with
Docker RSS or generalize these synthetic ranges to 90-day history.

The packaged API chart-read p95 seconds over 40 samples per trial were
idle `0.125/0.139/0.108` and during repeated standalone backtests
`0.168/0.161/0.176`; rank-read p95 were idle
`0.141/0.175/0.102`, loaded `0.177/0.189/0.170`.
Each loaded trial contained 40 successful standalone requests. The
recorded fixture's final-candle close→WebSocket receipt seconds were
idle `0.0972/0.0372/0.0619` and during standalone backtests
`0.0751/0.1237/0.0891`; all three loaded receipts overlapped their
backtest loop. No browser paint, external exchange clock offset or
provider outage was measured.

The search JSON retains **every request-latency sample, per-trial p95
and sample count**, queue oldest-ready samples and `pg_stat_activity`
lock-waiting *connection counts* (zero or one sampled; not DB wait time).
The `resource-snapshot-w3.txt` is one **post-trial** CPU/RSS snapshot,
not CPU or peak RSS under load. Generator and trace measured Python
allocation peaks only. Therefore 2.7 still lacks CPU/peak RSS and DB
wait-time evidence, and 2.8 still lacks process peak RSS, a genuinely
increasing *pinned historical* range and a browser-visible chart probe.
The backend fixture is real work but **not** a complete course capacity
proof. The first two packaged attempts were discarded: one 422 from
unencoded timezone `+`, then an invalid nested `SET TRANSACTION` in
the probe; the driver was fixed, the disposable project alone reset,
and the succeeding runs are the ones above. The initial observer-only
trace was also discarded. No failed trial was counted as PASS.

## Interpretation and remaining gate

The existing search schedules one in-flight candidate per run; three
workers cannot reliably accelerate a *single* run. Two independent runs
can occupy multiple workers, but drift in database state, cache warmth
and other laptop workloads make these figures a directional local
observation only. Rank refresh and PostgreSQL writes share the
candidate transaction; sampling lock-wait counts is insufficient to
diagnose SQL wait time. The course §32 scalability/performance drivers
and §§40/43 example of 100,000 candidate backtests motivate the test,
but the incomplete 1,000 attempt and short synthetic fixture **cannot**
prove 100,000/day, a hosted SLO, or the V2 topology. No Redis,
parallel-per-run admission, projector or isolated model worker was
measured here. The future [V2 stage evidence](../architecture/refinement-verification.md)
belongs to #82, not this PRE-V2 baseline.

Next: run each comparison from a restored identical PostgreSQL snapshot,
collect concurrent per-container CPU/peak RSS and PostgreSQL wait
durations, repeat the bounded 1,000 scenario three times under an
approved longer laptop budget, and measure an actual browser chart
session plus pinned larger historical ranges. Do not check 2.7 or 2.8
until those missing observations and their named Actions gates pass.

## Local verification status

The isolated validator passed 265 backend unit tests, 19 selected
PostgreSQL/search/live-candle integration tests, Ruff check/format,
Mypy (65 source files), and import contracts (2 kept). Strict OpenSpec
validation passed for 8 specs and 16 changes; the Markdown link
check passed for 181 files. The full local web Docker build **did not
pass**: its first attempt had 119/124 Vitest tests pass and its
sequential retry had 120/124 pass. To isolate a branch regression,
`git archive origin/main web` was extracted to an external temporary
directory and `docker build --no-cache --progress=plain -f
<web>/Dockerfile <web>` was run on the clean baseline, followed
sequentially by the **same** no-cache build against this branch's `web/`
with benchmark containers stopped. The Git web tree ID is identical on
both revisions: `698ba350e465b0063969c709421f4dfc8bd1a400`.
The clean `main` build failed **3/124**:

| Clean `origin/main` failing test | Observed failure |
|---|---|
| `App.test.tsx` — navigates from an actual stored trade and clears only the matching chart selection | Vitest 5,000 ms test timeout |
| `server.test.mjs` — times out a REST request when the API accepts but never responds | 8,317 ms, asserted `<7,000` ms |
| `Backtest.test.tsx` — loads definitions, runs a backtest, renders metrics, chart candles, and selects trades in place | Vitest 5,000 ms test timeout |

The identically configured benchmark-head build failed **4/124**:

| Benchmark-head failing test | Observed failure |
|---|---|
| `App.test.tsx` — toggles between light and dark mode and persists the choice | Vitest 5,000 ms test timeout |
| `server.test.mjs` — bounds a research write without retrying when response headers were sent: false | 8,440 ms, asserted `<7,000` ms |
| `Backtest.test.tsx` — loads definitions, runs a backtest, renders metrics, chart candles, and selects trades in place | Vitest 5,000 ms test timeout |
| `Discovery.test.tsx` — keeps the selected experiment chart inside its symbol and timeframe | Vitest 5,000 ms test timeout |

The invariant web tree and differing timeout victims implicate
local timing/load sensitivity, not changed frontend behavior; they do
**not** identify a unique scheduler cause or make either local build
green. Other pre-existing stacks were not stopped or altered. No web
files, assertions or timeouts were changed. The full integration suite,
security scanner and final browser smoke were **not run** in this
isolated benchmark pass. Do not interpret focused gates or the
baseline comparison as a passing full `make validate`; use exact-head
GitHub Actions for the remote web and other named checks.

Raw JSON and one explicitly non-peak resource snapshot:
[`issue64-pre-v2-raw.tar.gz`](evidence/issue64-pre-v2-raw.tar.gz)
(archive SHA-256
`ea4b99103469c48f424428d37e86caba30948fe07869e1b866cf27e283cde791`,
33,887 bytes). Key member SHA-256 hashes:
`generator.json` `2d3f7993a7f71b3534ba45da9bbb7b7623b16ae7b69ed0967cf7fbdd57e4880e`;
`trace.json` `c098a880913c8ed9aee0e664e0b7f6397c83b17fd09d09159b9273655518dc4b`;
`search-1000-w1-one-run.json`
`d742bdfe7ef3f0a72cb99363d0404378f6ea7f4aacc23999ab30a5b4168d4bb7`;
`latency-api-w1.json`
`c441cd7681cdc77adae145a771434ea9f17f3d6b8b88fee326d3fcf30751f7a2`;
`latency-candle-w1.json`
`1b826c78d93ead76322e584a8135448c8cc7136dc214855efe86695b6401525f`.
