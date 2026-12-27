# Issue #64 PRE-V2 benchmark — partial, recorded-source baseline

**Status: incomplete for OpenSpec 2.7 and 2.8.** The equal-start, resource,
trace-RSS and browser follow-up below is additional synthetic-fixture evidence,
not historical-market capacity or passing CI. The initial trial ran on Docker Desktop's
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
