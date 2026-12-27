# Issue #64 PRE-V2 benchmark — partial, recorded-source baseline

**Status: incomplete for OpenSpec 2.7 and 2.8.** The early sections retain
synthetic-fixture evidence. The [historical follow-up](#historical-data-follow-up-separate-from-the-synthetic-baseline)
adds pinned market data, completed and censored comparisons, historical
trace/API/browser samples and explicit acceptance gaps. Neither section
establishes general capacity or substitutes for passing exact-head CI.
The initial trial ran on Docker Desktop's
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

The following follow-up addresses the equal-start, resource, bounded
1,000-candidate and browser gaps. It does not supply historical-market
ranges, exact PostgreSQL query wait durations or the missing Actions gates.
Do not check 2.7 or 2.8 until their complete acceptance evidence and named
checks pass.

## Follow-up: isolated equal-start fixture trials

Raw files, including warm-ups, incomplete 540-second attempts and separate
corrected-wait reruns: [follow-up archive](evidence/issue64-pre-v2-followup-raw.tar.gz)
(SHA-256 `e14e3b9cd5eded8d03f74b78232b8c4c68113dd4889881988a3f2d5e82bd393f`,
200 JSON files). The [browser observations](evidence/issue64-browser.json)
and [visible chart screenshot](evidence/issue64-followup-chart.png) are separate.
The repository and available local issue #64 files had **no historical candle
archive**; all follow-up workloads use `history(120)`'s deterministic BTCUSDT
1m synthetic fixture. The Docker Desktop Linux engine had 8 visible CPUs and
8,184,819,712 bytes; these observations are local fixture measurements, not
live Binance, a hosted SLO or 100,000 candidates/day.

From the repository root, with the *disposable* env file and images described
above, the exact sequential coordinator command was:

```powershell
$e = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-pre-v2-20261226'
$out = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-followup-20261227'
python scripts/pre_v2_followup.py --env-file (Join-Path $e 'disposable.env') `
  --evidence $out --trials 3
```

Each trial removes **only** Compose project `csl64-pre-v2-20261226` and its
volumes, recreates PostgreSQL with the same migrations and packaged
API/worker images, warms it with one completed 11-candidate run, then seeds
the same pinned versions and dataset for the measured run. Every warm-up
completed 11/11 on the same dataset hash
`c76829724552a46fd3a1fe62291634d98f4934fc8bfdaff7ab46de11d91e22d3`.
This is an identical
*logical seed procedure*, not a byte-for-byte restored database snapshot:
database transaction IDs and warming/cache states can still differ. The
same 3 CPU / 1,536 MiB total worker budget was split 3 CPU / 1,536 MiB
for one worker or 1 CPU / 512 MiB each for three; API remained 1 CPU /
512 MiB. Runs were sequential, with three fresh databases per scenario.
The old first-batch 11-candidate smoke had a different warm-up for the
two-run cases; it was discarded, not included in these rows.

The table uses the initial equal-start files for 11, 100 one-run and 1,000
one-run, and the separate corrected-active-wait files for the 100 and 1,000
two-run rows. Each completion count and duration is one **independent
trial**; `two` requests two independent runs, not parallel candidates within
a run. All shown trials have `succeeded = unique = requested`, zero failed
candidate jobs and zero queued/running candidate jobs at completion. Median
throughput counts persisted unique experiments divided by end-to-end
seconds. `CPU max` is the highest sampled Docker percentage for **one**
worker, not the sum across workers. `RSS max` is the largest `/proc/1/status`
`VmHWM` for **one** worker after the run, including warm-up and interpreter
baseline, not database memory. JSON retains every per-container Docker CPU
and cgroup-memory sample, API/DB samples and process high-water value.

| Candidates/run | Runs | Workers | Completed, each trial | Elapsed seconds, three trials | Median persisted/s | Worker CPU max | Worker process RSS max, MiB |
|---:|---:|---:|---|---|---:|---:|---:|
| 11 | one | 1 | 11/11 ×3 | 2.44, 2.49, 2.41 | 4.504 | 74.8% | 64.21 |
| 11 | one | 3 | 11/11 ×3 | 2.48, 3.18, 5.86 | 3.458 | 50.7% | 64.18 |
| 11 | two | 1 | 22/22 ×3 | 4.38, 5.45, 4.57 | 4.812 | 51.3% | 63.92 |
| 11 | two | 3 | 22/22 ×3 | 5.98, 6.63, 7.07 | 3.318 | 80.0% | 64.23 |
| 100 | one | 1 | 100/100 ×3 | 21.80, 19.36, 23.86 | 4.588 | 115.7% | 64.53 |
| 100 | one | 3 | 100/100 ×3 | 30.43, 31.06, 23.14 | 3.286 | 94.5% | 64.46 |
| 100 | two | 1 | 200/200 ×3 | 42.90, 43.80, 42.50 | 4.658 | 100.8% | 64.80 |
| 100 | two | 3 | 200/200 ×3 | 34.50, 34.40, 35.60 | 5.800 | 95.1% | 64.66 |
| 1,000 | one | 1 | 1,000/1,000 ×3 | 293.46, 326.37, 300.87 | 3.324 | 123.4% | 67.92 |
| 1,000 | one | 3 | 1,000/1,000 ×3 | 320.60, 336.15, 337.57 | 2.975 | 94.6% | 67.35 |
| 1,000 | two | 1 | 2,000/2,000 ×3 | 788.60, 761.80, 797.20 | 2.536 | 138.0% | 71.91 |
| 1,000 | two | 3 | 2,000/2,000 ×3 | 630.60, 637.30, 626.60 | 3.172 | 106.3% | 72.09 |

The first two-run 1,000-candidate deadline was **540 seconds**: one worker
persisted `1552/1590/1568` of 2,000, three persisted
`1842/1845/1876` of 2,000; all six attempts were **incomplete**, paused
and retained in the archive. The isolated 900-second rerun completed
2,000/2,000 six times in `733.50/739.90/717.40` seconds for one worker and
`612.20/601.10/608.40` for three; those raw results are retained too.
The later corrected-active-wait rerun (900 seconds, table above) is the
source for the reported 1,000 two-run figures. The previously recorded
10,000-item **generator-only** throughput remains separate from all
persisted-evaluation throughput.

The initial and 900-second follow-up batches accidentally counted
**idle** PostgreSQL connections in their `database_any_wait_samples`; their
`database_wait_backend_seconds_estimate` fields are invalid and **must not**
be interpreted as database contention. After a failing unit guard, the
observer was corrected to sample only active, waiting *client backends*
other than its own. In the 12 corrected two-run trials (100 and 1,000
per run × one and three workers × three repeats), the resulting
sampled waiting-backend-seconds were:

| Candidates/run | Workers | Active-wait backend-seconds, three trials | Samples per trial |
|---:|---:|---|---|
| 100 | 1 | 4.44, 4.23, 6.07 | 61, 63, 62 |
| 100 | 3 | 2.36, 7.09, 11.52 | 47, 46, 49 |
| 1,000 | 1 | 43.60, 34.42, 38.26 | 1,040, 1,015, 1,046 |
| 1,000 | 3 | 302.77, 269.06, 304.04 | 783, 790, 776 |

These are **sampled occupancy integrals** (backend count × time between
polls, sampled roughly every 0.5 seconds plus query time), not exact
per-query wait durations. Short events can be missed and the metric
includes active I/O/Client waits as well as locks. The three-worker
1,000/two-run trials observed a lock-wait count of one at some polls;
one-worker trials observed zero at their polls. Higher sampled waiting
occupancy accompanies the faster completed three-worker two-run fixture;
this does not prove the SQL bottleneck or predict production scaling.
Separate per-request chart p95s and sample counts remain in each trial's
raw JSON; the corrected 1,000/two-run chart p95s were
`115.0/105.0/110.5` ms (one worker) and `130.0/132.1/150.6` ms
(three workers).

### Fresh-process trace parity and packaged browser

To compare peak RSS without inheriting previous trials' process
high-water marks, each of 18 trace/plain trials ran in its **own** capped
validator process (`--cpus 1 --memory 768m --network none`), three trials
at each 120/720/1,440-candle range and trace mode. Both variants run
the **same signal-observing warm-up simulation** before timing or RSS
sampling, retaining its output; only the timed operation differs. The
per-trial JSON files in `trace-equal-prelude/` retain durations, sampled `/proc/self/status`
`VmRSS` peaks (5 ms sampling interval), Python allocation peaks, hashes
and trade counts. The first 18 `trace-fresh-process/` trials had unequal
pre-measurement state and are **discarded as comparison evidence**, but
retained in the archive. Reproduce one accepted trial from the repository root:

```powershell
$root = (Get-Location).Path
docker run --rm --cpus 1 --memory 768m --network none `
  -e PYTHONPATH=/workspace:/workspace/backend/src `
  -v "${root}:/workspace:ro" -v "${out}:/evidence" `
  csl64-pre-v2-20261226-validator /app/.venv/bin/python `
  /workspace/scripts/pre_v2_baseline.py trace --isolated-trial `
  --range 720 --with-trace --trials 1 --out /evidence/trace-720.json
```

| Candles | Variant | Seconds, three fresh processes | Peak process RSS, MiB | Trades |
|---:|---|---|---|---:|
| 120 | plain | 0.029, 0.035, 0.042 | 38.91, 39.01, 39.14 | 13 |
| 120 | full trace | 0.706, 0.583, 0.653 | 38.26, 38.31, 38.27 | 13 |
| 720 | plain | 0.237, 0.305, 0.237 | 40.24, 40.09, 40.15 | 84 |
| 720 | full trace | 0.915, 0.931, 1.035 | 39.73, 39.65, 39.68 | 84 |
| 1,440 | plain | 0.486, 0.488, 0.485 | 41.44, 41.13, 41.25 | 169 |
| 1,440 | full trace | 1.265, 1.208, 1.309 | 41.95, 42.20, 42.01 | 169 |

All six samples per range had identical dataset, trade, equity and metrics
hashes; full-trace signal counts were 119/719/1,439 respectively. The
trace path resolves and validates a definition and re-simulates; its
timing includes more than a plain simulation. RSS samples can miss
sub-5 ms peaks. The increasing ranges are pinned *synthetic*, not
historical 90-day datasets.

For a browser-visible probe, the unchanged web tree was built with
`npm ci --offline --no-audit --no-fund` then `npm run build`, served by
`web/server.mjs` locally, and connected only to the disposable packaged
API through a temporary loopback port. In the Chromium tab, `Date.now`
was pinned to the fixture's 2026-01-01 02:00 UTC for history selection
without changing product code. Chart 1's 1m view displayed real rendered
canvas bars for its 100 stored fixture candles; the three other default
charts have no matching fixture history. Each trial switched chart 1
from 5m to 1m and measured the click to completed `/api/candles` request,
no loading/error state, visible chart canvas and two animation frames:
idle `114.7/102.7/69.0` ms; while **40 real standalone backtests per
trial** ran, `137.0/165.2/167.3` ms. All six chart observations settled;
all 120 loaded-trial backtest requests succeeded, with one or two completed
by the chart observation. Corresponding browser candle Resource Timing
durations were idle `73.9/57.4/55.2` ms and loaded
`104.7/123.1/122.8` ms. The JSON and screenshot link above record the
method and raw samples. This measures a browser-session interaction
ending after two frames, **not** a timestamp of the actual painted pixels
or provider live-feed latency. The earlier packaged API/recorded-final
latency probes remain the separate idle/loaded API and WebSocket evidence.

**Remaining gate:** Historical candles were not locally available, so
neither the search figures nor trace ranges prove performance on pinned
genuine history. The logical fresh-and-warm database procedure is not
a byte-identical restored snapshot; DB waits are sampled occupancy, not
exact query waits. The unchanged web tree still has timing-sensitive
local failures versus clean `origin/main` (see below), and
[exact-head Actions run 51979259272](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51979259272)
did not run any of its seven job steps because GitHub reported failed
account payments or a spending-limit block. Do not retry Actions until
that account-level block is resolved by an authorized owner. Do not mark
2.7–2.8 done or merge this PR on the basis of this fixture evidence.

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
security scanner and final browser smoke were **not run** in that
initial isolated benchmark pass. For this follow-up, with only the
disposable packaged stack running, the full integration suite passed
**109 tests, 3 skipped** on a fresh database with the packaged web
server present. A first integration attempt missing the web container
failed its web DNS smoke test (108 passed, 3 skipped); a second attempt
with the web service present had one intermittent worker blocked-claim
test fail (108 passed, 3 skipped); the failing worker test passed alone
and the fresh-database full rerun passed. No test was skipped or
modified to change these results. The precise cause of that worker
timing failure is not established.

With the disposable benchmark stack **stopped**, a separate Windows
host run of `npm ci --offline --no-audit --no-fund`, web ESLint,
Prettier, TypeScript, `npm run build` and `npm run test` passed;
the last reported **124/124**. This is not the same no-cache Docker
build environment as the red baseline/head comparison above, and
the web tree has not changed. The follow-up backend validator passed
272 unit tests, Ruff check/format, Mypy (66 source files) and both
import contracts; strict OpenSpec validation passed 8 specs and 16
changes; Markdown links passed in 185 files. A full security scan,
full `make validate` and a green exact-head Actions run were **not**
obtained. None of these local results overrides the Actions billing
block or closes tasks 2.7–2.8.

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

## Historical-data follow-up (separate from the synthetic baseline)

PR #87 was subsequently merged as `24b07a76ac09096031e8c25422289b9f6378e507`
after all seven jobs passed in [Analyze Code run 52024779101, attempt 2](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52024779101).
The billing and local-web observations above describe **earlier attempts**,
not that final green run. This follow-up starts from that merge; it does
not reinterpret the synthetic results as market-data measurements.

The previously retained issue #64 trial directories contained measurements
and a synthetic generator, but no historical candle archive. For a
non-commercial academic experiment, use Binance Vision's
[official spot kline archive](https://data.binance.vision/) and
[dataset terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md)
(CC BY-NC-SA 4.0 for these datasets). Do not commit or redistribute the
raw market CSVs; keep the downloaded files in a scoped disposable directory.
The existing `backend/src/lab/market/archive.py` verifier pins:

| UTC month | Source and `.CHECKSUM` sidecar | Archive SHA-256 | Final 5m candles |
|---|---|---|---:|
| 2026-01 | [BTCUSDT-5m-2026-01.zip](https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-01.zip) | `0b95c0dd7a22e374604527581a896930058e6d5426e55d34c9ec3e118a6b979e` | 8,928 |
| 2026-02 | [BTCUSDT-5m-2026-02.zip](https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-02.zip) | `329314be85423f40b4ddcc77bde1c78c71bd8a7ff5915f342bf972b949e71e34` | 8,064 |
| 2026-03 | [BTCUSDT-5m-2026-03.zip](https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-03.zip) | `e4a615e1558cd80acff53593a4659d3addc933bdbed1149ed252b8588aaccb3c` | 8,928 |

Each sidecar is at the same URL with `.CHECKSUM` appended. The existing
reader checks the sidecar and ZIP checksum, one expected CSV, 12 columns,
microsecond UTC timestamps, close time, positive finite OHLC, nonnegative
volume, unique contiguous opens and final status. Its 25,920-candle
January 1 00:00–March 31 23:55 UTC normalization hashes to
`60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
The verifier reads the complete archive to validate its pins; search and
trace use only the first N validated final candles as simulation input.
These are historical prices replayed locally, **not** evidence of live
exchange publication time.
The packaged recorded-source ingest path requires contiguous final **1m**
candles, whereas these official archives contain **5m** candles. Do not
invent intervening 1m prices or present file-append time as an exchange
close timestamp: keep the existing separate synthetic recorded-source
close→WebSocket probe as a publication-path measurement, with its source
and clock limitation explicit.

### Increasing-range trace evidence

Each measurement ran in a fresh capped Linux validator (`--network none`,
one CPU, 768 MiB), three independent processes per mode and range, on the
same archived 5m prefixes. Both modes retained the same untimed,
signal-observing warm-up simulation before timing and sampling process
RSS every 5 ms. The traced path additionally validates and re-simulates
the pinned experiment, so this is not a trace-callback-only overhead
comparison. Timings and `VmRSS` sampled peaks below are per trial, not
confidence bounds or whole-host high-water marks:

| Candles (UTC prefix) | Mode | Measured seconds ×3 | Peak process RSS MiB ×3 | Trades |
|---:|---|---|---|---:|
| 120 (Jan 1, 00:00–09:55) | plain | 0.026, 0.042, 0.033 | 40.75, 40.86, 40.02 | 15 |
| 120 | trace | 0.789, 1.218, 0.739 | 40.80, 40.80, 40.99 | 15 |
| 720 (Jan 1–3) | plain | 0.263, 0.207, 0.244 | 40.71, 39.57, 40.12 | 75 |
| 720 | trace | 0.839, 1.386, 0.996 | 40.96, 40.74, 40.57 | 75 |
| 1,440 (Jan 1–5) | plain | 0.401, 0.865, 0.556 | 41.91, 41.73, 41.48 | 160 |
| 1,440 | trace | 1.220, 1.415, 1.237 | 42.69, 41.75, 42.24 | 160 |

Within every range all six raw samples have identical dataset, trade,
equity and metric SHA-256 hashes. The full trace records 119, 719 or
1,439 ordered signal points; sampled RSS can miss shorter peaks. To
reproduce a single trial with the pinned archives in `$archive`:

```powershell
$root = (Get-Location).Path
docker run --rm --network none --cpus 1 --memory 768m `
  -e PYTHONPATH=/workspace:/workspace/backend/src `
  -v "${root}:/workspace:ro" -v "${archive}:/archive:ro" `
  -v "${evidence}:/evidence" -w /workspace `
  csl64-pre-v2-20261226-validator /app/.venv/bin/python `
  /workspace/scripts/pre_v2_baseline.py trace --isolated-trial `
  --range 720 --with-trace --trials 1 --archive-dir /archive `
  --out /evidence/trace-historical-720-with-t1.json
```

### Packaged historical search, one versus three workers

The isolated Compose project `csl64-pre-v2-20261226` used unpublished ports,
disposable credentials, its own network and PostgreSQL volumes, and disabled
news and external market feeds. Images built from this branch were API
`sha256:cc9831b6a9d0cae0b0426afc22a12ff4af61ab48f499512c273bebe27c613383`,
worker `sha256:ac62c3d925cfae74ccdf1174701c81c76df84eb3a657b038d2750c9b08cee249`
and validator `sha256:2e6ad8334c04b615971f2456f4efe27c113de38d380fe8fc77145b63b1618c43`.
For each attempt the coordinator removed **only this project's** previous
volumes, started a fresh database and identical packaged API, and warmed it
with an 11-candidate run before measuring. The one-worker case had a
three-CPU/1,536-MiB worker allowance; the three-worker case had three
one-CPU/512-MiB allowances. API and database limits were unchanged. All
measured workloads used the same first 120 final BTCUSDT 5m candles (Jan 1,
00:00–09:55 UTC, dataset hash
`a9020653a1a21d8b8b4cfadd12b4a8061884b20cbf3880d2d595b911ec8e3c45`),
fixed seed and pinned strategy definitions. One run executes candidates
sequentially; two runs admit **independent** runs concurrently. The 11- and
100-candidate scenarios use three versions per strategy. Every line below
contains three **fresh-stack** measured trials, not three reads of one run.

| Candidates/run | Runs | Workers | End-to-end seconds ×3 | Median unique persisted/s | Chart read p95 seconds ×3 |
|---:|---:|---:|---|---:|---|
| 11 | 1 | 1 | 2.553, 3.438, 3.495 | 3.200 | 0.097, 0.126, 0.171 |
| 11 | 1 | 3 | 6.310, 3.274, 5.433 | 2.025 | 0.129, 0.161, 0.147 |
| 11 | 2 | 1 | 5.529, 4.556, 5.342 | 4.118 | 0.095, 0.095, 0.083 |
| 11 | 2 | 3 | 8.204, 9.350, 7.092 | 2.682 | 0.162, 0.164, 0.105 |
| 100 | 1 | 1 | 26.463, 32.469, 23.772 | 3.779 | 0.122, 0.288, 0.093 |
| 100 | 1 | 3 | 32.037, 38.619, 27.984 | 3.121 | 0.151, 0.393, 0.130 |
| 100 | 2 | 1 | 58.398, 52.306, 48.260 | 3.824 | 0.170, 0.128, 0.100 |
| 100 | 2 | 3 | 35.048, 38.761, 38.158 | 5.241 | 0.152, 0.195, 0.156 |

All 24 measured runs completed: per trial
`requested = jobs = succeeded = unique = 11, 22, 100 or 200`, respectively,
with zero failed/remaining jobs and zero recorded read errors. A separate
first three-worker warm-up yielded one leaderboard **503** while workers
were active. It was rejected, not counted as a measured trial; a subsequent
fresh-stack retry completed. The recorded 503 is a failure observation,
not a successful read sample. The coordinator records sampled chart/rank
latencies, oldest-ready ages, active database waiting-backend counts,
`docker stats` CPU/cgroup memory and process `VmHWM` for each trial. Across
the 100-candidate one-run trials the *sampled* peak of an individual
worker's cgroup ranged from 106.6–114.2 MiB (one worker) and
109.3–111.5 MiB (three workers); for two runs these ranges were
99.2–112.7 and 108.7–109.3 MiB. `docker stats` snapshots are neither
summed simultaneous container peaks nor process high-water marks; raw
resource samples and individual `VmHWM` values must be inspected separately.
Sampled database waiting-backend seconds ranged from 0–9.50 per trial
and at most one lock-waiting backend was sampled. These estimates are
not exact query wait durations or evidence that PostgreSQL dominates.
The 100-candidate two-run median improved with three workers, but
single-run results and 11-candidate two-run results did not. Do not
extrapolate the short trials to 100,000 backtests/day. Generator-only
throughput remains the separate **synthetic** 10,000-item figure above;
those candidates were not persisted or evaluated.

### Packaged historical API under standalone backtests

On the same isolated packaged API after a completed historical search,
`pre_v2_latency.py` issued 40 chart and 40 leaderboard reads in each
of three idle trials, then repeated those reads concurrently with 40
standalone nonpersisting historical 5m backtests in each of three loaded
trials. Client timeout was 15 seconds per request. All six trials had
the expected 40/40 read samples, all loaded trials had 40 backtest
samples, and none recorded an HTTP or transport failure:

| Mode | Chart read p95 seconds ×3 | Rank read p95 seconds ×3 | Backtest p95 seconds ×3 |
|---|---|---|---|
| Idle | 0.239, 0.178, 0.162 | 0.181, 0.173, 0.165 | No backtests |
| Standalone backtests | 0.254, 0.232, 0.227 | 0.203, 0.255, 0.278 | 0.250, 0.201, 0.224 |

These are local client→packaged-API response times for the same seeded
120-candle archived range, not browser render or external exchange
latencies. The separate 1m recorded-final WebSocket fixture is necessary
for the live-ingest path; its source-file append is **not** Binance close.

On a fresh disposable packaged stack, the unchanged recorded **synthetic
1m** source appended six finals to its private feed and observed the
subscribed WebSocket on the same monotonic clock, with an eight-second
receipt timeout per candle. Idle append→receipt durations were
`0.0836/0.0550/0.0735` seconds; loaded durations were
`0.0961/0.1713/0.0610` seconds. Each loaded trial made 40 successful
standalone backtest requests and all three receipts overlapped the
backtest task. The raw result includes UTC source-append and receipt
timestamps, all six candle keys and the per-trial overlap flags.
The three loaded measurements were under the five-second publication
threshold **for this recorded fixture**; no exchange close, external
clock offset, network disconnection or 5m historical live ingest was
measured.

### Censored historical 1,000-candidate attempts

The original historical matrix used a 360-second observation deadline for
one run and 900 seconds for two runs. These are observer deadlines, not
product duration-limit settings. At the deadline the observer requests
pause, waits two seconds and reads back counts; elapsed times below include
that readback. Preserve these attempts separately from any longer-deadline
completed comparison:

| Workers | Independent runs | Trial | Unique persisted / requested | Elapsed seconds | Observation |
|---:|---:|---:|---:|---:|---|
| 1 | 1 | 1 | 913 / 1,000 | 362.7 | Censored |
| 1 | 1 | 2 | 957 / 1,000 | 362.6 | Censored |
| 1 | 1 | 3 | 976 / 1,000 | 362.9 | Censored |
| 3 | 1 | 1 | 908 / 1,000 | 362.7 | Censored |
| 3 | 1 | 2 | 853 / 1,000 | 362.5 | Censored |
| 3 | 1 | 3 | 888 / 1,000 | 362.7 | Censored |
| 1 | 2 | 1 | 1,783 / 2,000 | 902.7 | Censored |
| 1 | 2 | 2 | 1,678 / 2,000 | 902.7 | Censored |

No request errors were recorded in these eight measured attempts. They
are not eight completed workloads: unscheduled candidates must not be
counted as failures or successful evaluations. The original background
shell handle later reported `Shell.NotFoundError`; a read-only inspection
initially found the second two-run validator still active, so it was left
alone. At the next reconciliation neither the coordinator nor its scoped
containers was running. No measured output exists for one-worker/two-run
trial 3 or the three three-worker/two-run trials; these four are **not
observed**, not completed or timed-out measurements.

The slowest recorded rates were approximately 853/362.5 = 2.35
persisted/s for one run and 1,678/902.7 = 1.86 persisted/s for two runs.
A separate matched follow-up therefore uses 600 seconds for both
single-run worker counts and 1,350 seconds for both two-run worker counts,
with exactly three trials per combination. These bounds allow headroom
above the observed approximately 425- and 1,076-second linear completion
estimates; they are not a guarantee that completion will occur. Original
censored files remain untouched and longer-deadline output is retained
separately. The follow-up uses the same pre-V2 images and revision
`24b07a76ac09096031e8c25422289b9f6378e507`, not the subsequently merged
#77 implementation at `ec9166a6c9b87479286dd907f0698f8b22247cd6`.

The longer-deadline single-run follow-up completed all six workloads:
one-worker durations were `497.61/398.13/382.51` seconds and three-worker
durations were `416.96/438.94/433.92` seconds. Each trial persisted exactly
1,000 unique successful results with zero failed or remaining candidate
jobs and no recorded request or resource-monitor errors. Median throughput
was approximately 2.512 versus 2.305 persisted experiments/second:
additional workers did not improve this sequential single-run workload.

All three one-worker/two-run follow-ups still missed the 1,350-second
observation deadline, persisting `1,919/1,814/1,746` of 2,000 in
`1352.95/1352.53/1352.84` seconds. Each recorded zero failed candidate
jobs and no request/resource-monitor errors. Their queued/running
candidate counts at readback were `0/1/0`; the rest of the requested
candidates had not yet produced a result. These are three retained
**failed completion attempts**, not a completed-comparison median. Do
not report the saved fraction as full completion or silently raise
deadlines again to obtain a favorable capacity claim.

The three-worker/two-run follow-up completed all 2,000 unique successful
experiments in `1130.60/902.17/936.55` seconds, with zero failed/remaining
candidate jobs and no request or resource-monitor errors. Its completed
median was 2.135 persisted experiments/second. Because all three
one-worker counterparts are censored, **there is no completed matched
two-run speedup percentage**. The evidence supports completion within
this bound for three workers on this host, not a general throughput
promise. No further deadline extensions were attempted.

| Workers | Runs | Chart read p95 seconds ×3 | Chart/rank sample count per trial | Max sampled individual-worker CPU percent ×3 | Max individual-worker process VmHWM MiB ×3 |
|---:|---:|---|---|---|---|
| 1 | 1 | 0.186, 0.131, 0.109 | 606, 528, 515 | 110.39, 106.16, 104.74 | 67.65, 67.63, 66.91 |
| 3 | 1 | 0.132, 0.138, 0.127 | 543, 567, 564 | 105.83, 92.53, 112.01 | 63.48, 67.92, 67.76 |
| 1 | 2 (censored) | 0.189, 0.199, 0.239 | 1509, 1469, 1435 | 145.41, 133.00, 145.46 | 71.91, 71.25, 70.62 |
| 3 | 2 | 0.222, 0.147, 0.153 | 1215, 1066, 1092 | 99.42, 95.60, 84.85 | 66.77, 68.89, 71.98 |

Each row retains every per-container sample, not just these maxima.
Docker CPU percentages can exceed 100% when a container uses more than
one CPU; a maximum individual worker is not aggregate utilization.
`VmHWM` includes interpreter startup and warm-up, unlike a sampled cgroup
peak. Sampled active waiting-backend seconds were
`58.50/48.45/68.51` for the censored one-worker/two-run trials and
`687.48/530.39/571.76` for the completed three-worker/two-run trials.
These occupancy estimates include active I/O/client waits, may miss short
events and do not isolate a query or prove a root bottleneck. More
workers were not a universal improvement: source sequencing, repeated
history access, simulation and synchronous persistence/ranking remain
candidate costs, not a diagnosed SQL-only fault. Product optimization
belongs in a separate approved change.

### Longer historical standalone workload and browser

With search load stopped, a fresh disposable database was seeded with the
first 1,440 archived 5m candles. The same API probe retained three idle
and three loaded trials, 40 chart reads and 40 rank reads per trial,
plus 40 nonpersisting standalone backtests per loaded trial over all
1,440 candles. No request failures were recorded; request timeout was
15 seconds. Chart p95 seconds were idle `0.2875/0.2789/0.2794` and
loaded `0.6154/0.4645/0.5632`; rank p95s were idle
`0.1685/0.1491/0.1417` and loaded `0.4247/0.4477/0.4981`.
Loaded backtest p95s were `0.5552/0.5054/0.5574` seconds.

The unchanged production web build was served by `web/server.mjs` at
loopback port 15174, proxying the original packaged API at port 18065.
In the Chromium tab only, `Date.now` was pinned to Jan 6, 2026 00:00 UTC,
so Chart 1's normal 100-candle request selected archived prices. Switching
Chart 1 from 15m to 5m settled with visible canvases, no chart error/loading
message and two animation frames in idle
`443.4/209.4/164.4` ms and loaded `192.2/155.1/360.5` ms.
Browser candle Resource Timing durations were idle
`324.5/151.6/105.0` ms and loaded `147.3/111.7/314.8` ms.
All three loaded observations overlapped 40 serial real standalone
backtests over the 1,440-candle archived range; all 120 requests succeeded.
The interaction deadline was 10 seconds, request timeout 15 seconds.
Other default chart contexts were not seeded. Raw method and six samples:
[`issue64-historical-browser.json`](evidence/issue64-historical-browser.json).
This is not an instrumented pixel-paint timestamp, exchange latency,
proof of general event-loop isolation, or a concurrent browser/search
measurement. The simultaneous search measurements above are API chart
reads, not browser paints.

**Acceptance limitations as of sealed #89:** 2.7 remained unchecked: the 1,000-candidate
two-run one-worker side has no complete matched repetitions; database
waits are sampled occupancy, not exact query durations; and browser
observations overlapped standalone backtests, not durable search.
2.8's historical trace and API/browser samples were retained, but
final-candle samples remain the explicitly synthetic 1m recorded source
with a 120-candle standalone workload, not historical long-range load or
an external 5m exchange-close measurement. Its named exact-head checks
were also required before checking it. These gaps are not silently
waived by passing regression tests.

### Retained evidence and provenance

The sealed pre-V2 bundle
[`issue64-historical-raw.tar.gz`](evidence/issue64-historical-raw.tar.gz)
has SHA-256
`db86c76c276fe22bf327a8ebc3d11f41abde63230557c804c020877a8b664f97`.
It retains 159 measurement/index/manifest/log files plus the benchmark
Python sources and a manifest of their hashes, original image IDs,
base revision and limitations. Raw market ZIPs/CSVs and the disposable
credential file are excluded. The initial bootstrap failure occurred
before measurement: PostgreSQL's transient initialization server briefly
satisfied readiness before the TCP server restarted, and `db-bootstrap`
received `the database system is starting up`. The first follow-up log
is retained; one fresh-stack retry ran the twelve measured attempts.
No product readiness or timeout behavior was modified.

Reproduce a fresh-stack archived search trial from the repository root
using the existing disposable environment file and the downloaded three
archives with their `.CHECKSUM` files:

```powershell
$archive = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-historical-20261227'
python -c "from pathlib import Path;from scripts.pre_v2_followup import measure;import sys;r=Path(sys.argv[1]);e=r/'reproduction';e.mkdir(exist_ok=True);measure(r/'disposable.env',e,3,2,1000,1350,1,r,120)" $archive
```

This command resets only Compose project `csl64-pre-v2-20261226` and its
volumes; never run it alongside another trial of that project. Create
fresh nonproduction credentials locally as described above. Reproduction
after integrating a newer `main` must use the original pinned images
or check out the original product revision with these retained benchmark
sources; it is not automatically the same pre-V2 experiment.

### Integrated-branch local validation

After sealing the pre-V2 bundle, the branch merged main at
`ec9166a6c9b87479286dd907f0698f8b22247cd6` without conflicts.
Subsequent validation checks the integrated source tree, not the runtime
used for the measurements. Strict OpenSpec validation passed all 8
current specs and 16 active changes. Before integration, the targeted
benchmark suite passed 15 tests, Ruff check/format passed and Mypy passed
67 source files; those results are not a substitute for integrated checks.

The first integrated Docker web build failed: Vitest reported **90 passed,
32 failed, one unhandled worker-start error**, and only 122 of the expected
124 tests were reported because `marketData.test.ts` could not start its
fork worker. The build ran concurrently with other local validation.
This is a failed local gate, not a waived timeout or a passing build.
Tests, assertions, worker settings and timeouts were not modified.
The branch and merged main have the identical Git web tree
`698ba350e465b0063969c709421f4dfc8bd1a400`; the failed build included
timeout and assertion failures across App, Backtest, ChartPanel, Discovery
and News tests. An unchanged tree establishes no introduced frontend diff,
not a passing baseline or a diagnosed unique scheduler cause.

The sequential Windows-host commands `npm run lint`, `format:check`,
`typecheck`, `test` and `build` all passed, including **124/124 tests**.
The subsequent isolated Docker web build still failed: **92 passed,
25 failed, one worker error**, with only 117 of 124 tests reported.
No third Docker retry or test-setting change was made. The different
environments' outcomes are retained separately; the host success does
not turn the Docker build green.

The integrated full backend unit suite initially reported **283 passed,
6 failed** during overlapping validation: five subprocess/child-readiness
timeouts and one unexpected trace error-reason assertion. The eight
trace error-reason cases passed alone, then the full sequential rerun
passed **289/289** in 83.09 seconds without test or source changes.
The precise cause of the first trace mismatch is not established.
Integrated Mypy passed 71 source files; Ruff check/format passed 117 files;
both import-boundary contracts passed. Markdown links passed in all 185
files. The first security command reached its 600-second shell bound;
the still-running scanner was observed to exit 1, so it is **not** a
passing security check. A same-policy diagnostic scan retains its own
output separately. Integration and exact-head Actions evidence are not
yet established for this batch.
The subsequent same-policy security diagnostic completed with **exit 0**,
reporting zero qualifying vulnerabilities in `backend/uv.lock` and
`web/package-lock.json`, without exclusions or policy changes. This
successful scan is distinct from the earlier timed-shell/exit-1 attempt.
The separate
[`validation log bundle`](evidence/issue64-historical-validation-raw.tar.gz)
(SHA-256 `c98e5ffd901313d64fc5a148cc330ee207c7003df2d0182cf8307c3dcd6a2814`)
retains both failed Docker web build logs, the successful host web and
isolated unit logs, the security diagnostic output, the disposable
validation overlay and their manifest. It contains no credential file.

### PR #89 CI and marker-test synchronization

[Analyze Code run 52086148691](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52086148691)
on head `b4ad67a626030f76c026302f2020cb4084b10878` passed spec, lint,
unit, integration, build and docs, but failed web (**123 passed, 1 failed**).
The optional `build-and-publish` job was skipped. The failing assertion
in `ChartPanel.trace.test.tsx` expected historical signal/entry/exit markers
but read an empty marker array immediately after the historical-window
region appeared. The same failure reproduced locally on focused
repetition 3 before the fix.

The region is rendered from loaded page state; marker application occurs
in a separate React effect. Waiting for the region alone does not await
that imperative effect. The test now waits for its unchanged complete
marker assertion using the existing Testing Library `waitFor` default,
matching the selected-execution assertion later in the same test.
No product behavior, marker expectation, timeout or runner setting changed.
Afterward, ten full trace-file repetitions passed (8 tests each), then
the full host web suite passed 124/124 with lint, formatting and TypeScript.
This test-only synchronization fix requires its own new exact-head CI run;
the previous six passing jobs do not establish a green run for the new head.

## 2.7–2.8 acceptance crosswalk against the sealed pre-V2 evidence

PR #90 merged the #89 evidence at
`7c243e5a27876ca8ae1698d8d207117c5f362fbf`. The following
comparison preserves its measured pre-V2 product revision rather than
running the subsequently changed product as if it were the baseline.
The historical source revision is
`24b07a76ac09096031e8c25422289b9f6378e507`. The sealed 159-file
archive above was rechecked against **every** manifest member SHA-256 before
this follow-up; all matched. Its original eight censored 360/900-second
attempts and three censored one-worker/two-run 1,350-second follow-ups are
retained, not replaced by completed samples or extrapolated durations.

| Acceptance requirement | Existing measured evidence | Remaining boundary |
|---|---|---|
| 2.7 equal 1/3-worker workload, three trials and reconciled success/failure | Historical 11/100 one- and two-run rows above; 1,000 single-run six completions, sealed three-worker/two-run three completions and three new one-worker/two-run completions below, all pinned to the same first 120 archived 5m candles and pre-V2 images. Search JSON records requested, persisted unique, failed and remaining per trial. | Earlier one-worker/two-run 1,350-second attempts remain censored. The completed follow-up used a 2,100-second observation deadline instead of 1,350 seconds and ran on a later fresh stack; this is an observed local comparison, not a causal speedup experiment. |
| 2.7 resources, queue/DB waits and API/chart latency during durable search | Per-trial Docker CPU/cgroup samples, process `VmHWM`, oldest-ready age, chart/rank p95 and sample counts in the sealed archive; the new browser follow-up below observes three actual chart interactions in each of six fresh-stack 200-candidate searches. | Waiting-backend-seconds are sampled occupancy, not exact per-query wait time. The browser's two-frame observation is not an instrumented pixel-paint timestamp. |
| 2.7 separate generator-only throughput | 10,000 distinct synthetic generated candidates, three runs and list hash above; zero were simulated, persisted or ranked. | Do not use generated/s as completed evaluation throughput or infer a 100,000/day capacity. |
| 2.8 increasing-range trace/plain runtime, peak memory and trade parity | 120/720/1,440 archived 5m ranges × two modes × three fresh capped processes, with process RSS samples and identical trade/equity/metric hashes above. | Trace includes definition resolution, validation and re-simulation; sampled 5 ms RSS may miss shorter peaks. |
| 2.8 packaged API responsiveness idle versus standalone backtests | Historical 120- and 1,440-candle chart/rank reads, 40 reads per route per trial, three idle and three loaded trials, 40 successful standalone backtests per loaded trial; browser chart interactions during long historical standalone load are also recorded above. | Packaged local-client and two-frame browser timings are not exchange latency or a pixel-paint timestamp. |
| 2.8 final-candle latency idle versus standalone backtests | Recorded synthetic 1m file append→packaged WebSocket receipt, three idle and three loaded trials, 40 successful 120-candle standalone requests per loaded trial; timestamps, eight-second receipt timeout and overlap flags above. | No exchange-close or historical 5m live timing was measured. A longer archived standalone workload during the recorded 1m publication path has not been measured. |

New evidence must retain its own source/script/image hashes, fresh-stack
inputs, sample counts, observer deadlines, failures and censored outcomes;
it must not modify the sealed #89 bundle or imply a general speedup.

### Bounded completed historical two-run comparison

To close only the three missing completed one-worker samples, an external
coordinator reused the unchanged `scripts/pre_v2_followup.py` and
`scripts/pre_v2_search.py` with pinned #89 API/worker/validator image IDs.
Each trial used its own Compose project and network, fresh PostgreSQL
volumes, disposable credentials, the same 11-candidate warm-up, seed,
strategy versions, first 120 validated archived BTCUSDT 5m candles and
dataset hash `a9020653a1a21d8b8b4cfadd12b4a8061884b20cbf3880d2d595b911ec8e3c45`.
The total worker budget stayed at three CPUs and 1,536 MiB, with a
one-CPU/512-MiB packaged API. The longer **2,100-second observer deadline**
was chosen after the three 1,350-second censored attempts: those had
persisted 1,746–1,919 of 2,000 and did not show the remaining tail. The
longer bound was not applied to the sealed three-worker trials, which
completed before their 1,350-second deadline. All original censored files
remain in the #89 bundle; no incomplete attempt was converted to a success.

| Workers | Trial elapsed seconds ×3 | Persisted unique successes / requested each | Chart read p95 ms ×3 (samples) | Sampled peak individual worker CPU % ×3 | Peak individual worker `VmHWM` MiB ×3 |
|---:|---|---|---|---|---|
| 1 (new, 2,100 s bound) | 1085.19 / 971.72 / 971.39 | 2,000 / 2,000 ×3 | 142.0 / 110.7 / 111.9 (1,344 / 1,255 / 1,252) | 119.64 / 123.65 / 120.16 | 71.96 / 72.00 / 71.40 |
| 3 (#89 sealed, 1,350 s bound) | 1130.60 / 902.17 / 936.55 | 2,000 / 2,000 ×3 | 222.3 / 146.7 / 152.7 (1,215 / 1,066 / 1,092) | 99.42 / 95.60 / 84.85 | 66.77 / 68.89 / 71.98 |

Every new and sealed completed trial records `succeeded = unique =
requested = 2,000`, `failed = remaining = 0`, and no request or resource
observer errors. New raw resource sample counts are 1,044 / 945 / 942;
sealed three-worker counts are 1,770 / 1,440 / 1,495. New maximum
individual-worker sampled cgroup usage was 121.10 / 120.30 / 115.50 MiB,
versus sealed three-worker 122.50 / 120.20 / 122.20 MiB. These are not
whole-host peaks; per-container maxima cannot be summed as if simultaneous.
Both groups' chart and rank read samples are paired one-for-one.
Sampled waiting-backend occupancy was 45.31 / 51.61 / 41.50 backend-seconds
for one worker and 687.48 / 530.39 / 571.76 for three, **not** exact SQL
query wait time or proof of database bottleneck.

Median completed throughput was 2.058 versus 2.135 persisted/s for one
and three workers respectively (median elapsed 971.72 versus 936.55 s).
The observed three-worker median was approximately 3.8% higher, but
these groups ran at different times, with different observer deadlines
and fresh logical databases rather than byte-identical restored snapshots.
The sequential single-run median above still favored one worker, and the
three-worker two-run first trial was slower. No general worker-scaling
claim, steady-state capacity promise, or speedup from censored attempts
follows from these six completed observations.

### Browser chart responsiveness during durable search

The follow-up raw [acceptance bundle](evidence/issue64-acceptance-raw.tar.gz)
(SHA-256 `7a2003f005395c53eb3019e630ef873dcc6382b052bb54f0b02d38907d49af09`,
39 hashed files, 395,355 bytes) contains the three new one-worker 1,000-candidate
trial JSON/resource/warm-up files, six separate browser/search
JSON/resource/warm-up sets, the browser observer JSONs, screenshot,
external coordinator/observer scripts and their manifest. Its verifier
checked every member hash on re-extraction; the original sealed #89
archive remains unchanged. Credential files and market ZIP/CSV sources
are **not** included. The manifest pins the image IDs, dataset SHA-256,
benchmark script hashes and served web bundle hashes; only two web
test files differ between the original product revision and the current
web tree, not production frontend code.

The unchanged production `web/server.mjs` served a local production Vite
build via loopback to the original packaged API, which was published only
on a separate disposable stack's loopback port. The browser's clock was
pinned to Jan 1, 2026 10:00 UTC to request the normal 100 historical
BTCUSDT 5m chart candles from the same first-120-candle archived prefix
as search. Six fresh PostgreSQL projects each warmed 11 candidates then
ran **two independent 100-candidate durable searches**: three trials
with one worker, three with three. The same 3 CPU/1,536 MiB total
worker budget, API limit, seed, versions and dataset hash as the larger
comparison were used. The search observer deadline was 240 seconds,
and each chart interaction had a 10-second observation deadline.
After search candidate completions passed the warm-up's 11, each trial
switched Chart 1 from 15m to 5m three times, awaited the 5m candle
HTTP response, visible canvases without a loading/error message and
two animation frames. The 5m Resource Timing entries were cleared
before each click; counts of succeeded candidate jobs were read
before and after each interaction.

| Workers | Trial | Click→two frames ms (three interactions) | Candle resource ms (three interactions) | Completed candidates before→after first / last |
|---:|---:|---|---|---|
| 1 | 1 | 332.6 / 249.5 / 190.8 | 52.7 / 124.7 / 63.0 | 45→47 / 49→50 |
| 1 | 2 | 200.3 / 178.2 / 218.7 | 86.2 / 77.3 / 99.5 | 13→14 / 16→17 |
| 1 | 3 | 329.6 / 220.4 / 186.8 | 173.7 / 136.6 / 70.0 | 15→16 / 18→18 |
| 3 | 1 | 295.6 / 158.1 / 421.0 | 185.4 / 69.5 / 317.5 | 14→15 / 16→17 |
| 3 | 2 | 193.8 / 191.7 / 215.8 | 77.0 / 85.0 / 108.7 | 17→19 / 21→23 |
| 3 | 3 | 249.8 / 177.7 / 231.1 | 115.5 / 82.4 / 120.4 | 16→18 / 21→23 |

Each of the 18 observed interactions returned 100 historical candles,
HTTP 200 and visible canvases; none reached its deadline or produced
an observer error. Each of the six searches completed 200/200 unique
persisted successful candidate jobs with zero failed/remaining or
recorded request/resource errors. Some subsecond browser windows saw
no *new* completion, but all occurred after the warm-up and before
their durable search completed; candidate counts during observation
ranged 13–50 out of 211 including the warm-up. These samples show
browser chart responsiveness **during** a modest durable search, not
an instrumented paint timestamp under the 1,000-candidate run, an
exchange latency, or a causal effect of worker count.

To reproduce one browser trial from a checkout with the original
pre-V2 images, run the following **from the repository root**, on a
fresh disposable Docker stack (do not point `$out` at retained
measurements):

```powershell
$out = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-acceptance-20261227'
$archive = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-historical-20261227'
New-Item -ItemType Directory -Force $out | Out-Null
tar -xzf docs/operations/evidence/issue64-acceptance-raw.tar.gz -C $out
Copy-Item (Join-Path $out 'drivers\*') $out
$web = Join-Path $out 'web'
New-Item -ItemType Directory -Force $web | Out-Null
Copy-Item web/package.json,web/package-lock.json,web/.prettierignore,web/eslint.config.js,web/index.html,web/server.mjs,web/vite.config.ts,web/tsconfig*.json $web
Copy-Item web/src (Join-Path $web 'src') -Recurse
npm --prefix $web ci --offline --no-audit --no-fund
npm --prefix $web run build
$secrets = 1..3 | ForEach-Object { [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)).ToLowerInvariant() }
@("DB_ADMIN_PASSWORD=$($secrets[0])","DB_PASSWORD=$($secrets[1])","DB_MIGRATION_PASSWORD=$($secrets[2])","BENCHMARK_WORKER_CPUS=3","BENCHMARK_WORKER_MEMORY=1536m") | Set-Content (Join-Path $out 'disposable.env')
$env:PYTHONPATH = (Get-Location).Path
python (Join-Path $out 'browser-search.py') --workers 1 --trials 1
```

Before the command, verify the three monthly ZIPs **and** their
`.CHECKSUM` sidecars are present in `$archive`, and check the local
API/worker/validator image IDs against the acceptance manifest; this
command does not download or rebuild them. The observer's `--workers`
and `--trials` selectors create separately named projects and refuse
to overwrite an existing browser result. The included
`drivers/remaining-w1.py` records the one-worker 2,100-second
comparison; it is preserved **for audit only** and was not run
again for the browser observations. Do not run the default
hardcoded #89 project coordinator against an existing stack.

For 2.8, the increasing archived trace/plain parity, three idle
and three loaded historical 120- and 1,440-candle packaged API
trials, and three idle and three loaded recorded-final 1m
WebSocket samples with 40 successful standalone backtests per loaded
trial remain the sealed #89 evidence above. The recorded-final
probe uses **120 synthetic 1m candles**: the official 5m archive
cannot supply the contiguous 1m final ingest feed, and no
long-range historical standalone workload ran concurrently with
that final-candle probe. No exchange-close, external clock or
live-stream final-candle latency is claimed. This limitation
does not change the separate observed packaged API responses
under the long archived standalone workload.
