# Issue #62 — locally packaged browser acceptance

Run on 2026-12-26 against clean merged `main`
`5f2c38b9e27812d0683e66e73b268b15d8d0a6c8` in a **new, empty,
isolated** Compose project. The [preparation runbook](../../operations/local-runbook.md)
contains reusable commands for creating an empty project, validating the
three pinned archive/checksum pairs, importing twice, checking row bounds,
running opt-in cursor/normal-API checks and keeping existing data isolated.
Do not reuse the original project's volume or copy private environment
files. The [verification index](issue62-closeout-verification.md) maps
every checklist task to exact-SHA CI and focused tests.

## Image and preparation boundary

The exact CI-published GHCR web image was **inaccessible**. The web package
was instead built locally from the exact source, using an ignored
Dockerfile differing from `web/Dockerfile` **only** by changing the test
command to `npm run test -- --maxWorkers=1 --no-file-parallelism &&
npm run build` (after two concurrent Vitest builds timed out). The tests,
assertions, test timeout, base digests and production runtime stage did not
change; the sequential build passed **124/124 tests in 12 files** and
produced assets in **156.657 s**. Do not call the local image a CI registry
artifact. Local Docker image IDs, not registry digests:

| Service | Local image ID |
| --- | --- |
| API | `sha256:f48d3528907dda3b494a85e86cb3a6bb890653c22615ed2b3fd0f13f618ee5d8` |
| Migrator | `sha256:1438f793be57dc052cbd8b460d5263aec95e60b3814f8d16c2b6970fc7b81bfb` |
| Worker | `sha256:257c338d8e78fbd017f4d71fe1d8169bcdd623eeeb5e518032389a0056d1dfbf` |
| Web | `sha256:3373da9ea507bae395aedb0194e810d82f0c0042c9c0cc98ae494c2b3da0f8ab` |
| Validator | `sha256:641534216eae5a95059bb4c9a62281d167ba5e93534bf99cde776a1b46aea5bc` |

Isolated DB ready in **18.141 s**, API in **19.157 s** and API/worker/web
wait step in **23.562 s**. Read-only pinned archives were imported with
API/worker stopped; the two reports took **14.359 s** and **15.562 s**.
Each reported **25,920** final BTCUSDT 5m rows, from 2026-01-01 00:00
through 2026-03-31 23:55 UTC, and canonical hash
`60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
The opt-in packaged cursor check passed (one test in **22.75 s**; outer
command **35.719 s**), with unchanged `None` minute cursor. The normal
endpoint test passed (one test in **12.15 s**; outer command **21.641 s**):
incomplete April-extended range **400**, short/full/repeated full ranges
**200**, persisted identity and equal repeated metrics/trades. These are
the runbook's opt-in tests, not automatically executed by a bare `make
integration` without the archives. No corrupt checksum or conflicting
database row was injected in this packaged run; the focused exact-SHA
unit/integration tests cover those cases.

## Packaged UI observations

[Four distinct live panels](issue62-evidence/four-live-panels.png)
displayed BTCUSDT/ETHUSDT at 5m/15m/1h/4h; changing chart 1's timeframe
did not alter the other three and chart 1 was restored. This proves
independent **live** contexts, not historical coverage in all four.
The same packaged strategy versions were selected for both searches:
support/resistance `e26715b0-82b9-47e0-9f3a-cf4b6f720db3` v1,
Bollinger `f905849f-4853-41cb-a2f2-fcd89c98f48a` v1, RSI
`d4c14d7e-0a38-4fc3-9086-a0e44f39a8a8` v1 and MA
`e1c4b71d-6e50-464b-8388-edee6c4b02ab` v1. Both requests used
BTCUSDT 5m, the pinned interval, seed **42**, equity **10,000**, fees
**2 bps**, slippage **1 bps** and maximum **11** candidates.

| Run | ID | Result and timing |
| --- | --- | --- |
| 1 | `f896db26-7d14-4585-bc5a-ad1d5a2177b7` | 11/11, zero failed, `max_candidates`; 03:46:32.300579Z–03:49:08.098411Z, **155.798 s wall**. Stored `active_seconds=0` is not a meaningful active-duration measurement. Live Top-K changed. |
| 2 | `89eacfb9-b291-4acb-aa0e-157d347ac285` | [Paused at 8 tested](issue62-evidence/run2-paused.png), resumed on the **same ID**, then 11/11, zero failed, `max_candidates`; 03:50:41.021947Z–03:52:57.688667Z, **136.667 s wall**, stored active **58.907 s** (pause included). |

Six separately evaluated equalities across the two runs: **inputs=true;
limits=true; seed-42=true; indexed member sets and candidate job
states=true; ordered eligible scores and metrics=true; exclusions=true**.
Each run evaluated 11 distinct combinations (six pairs, four triples, a
quartet), nine eligible; indices **3 and 6** excluded with zero trades
and null profit factor/Sharpe, despite successful jobs. The context-wide
leaderboard also includes an earlier normal-API validator experiment;
these are **run-local** eligibility and comparison results, not
context-wide ranks.

From run 2, browser Inspect chart opened experiment
`193f46df-476d-4164-8189-bbfbbcadb49a` with 25,920 candles and
[selected final trade 342](issue62-evidence/terminal-chart.png).
Persisted `exit_reason=end_of_data`, `exit_time=2026-04-01T00:00:00Z`;
the final candle opens `2026-03-31T23:55:00Z`. The chart shows its
right-edge marker, but the edge label is clipped: the exact timestamp
comes from persisted trade readback. The saved MA v2 changed only fast
window to `10` (slow `21`); v1 stayed `8/21`, separately selectable
[in the browser](issue62-evidence/ma-versions.png). Keyboard-triggered
v1 replay created experiment `d3241240-f33a-4183-b319-9737151ccfeb`
with v1, seed 42, 25,920 candles and the canonical hash. Enter also
activated search, pause, resume, chart inspect, trade selection and theme;
theme switched dark to light and persisted.

**Limits and cleanup:** Unpinned historical ranges for the other panels
returned `missing or unfinished candle in requested range`; they were
**not verified** as historical charts. This run did **not** pull the
inaccessible CI GHCR image or run separate packaged negative-input,
conflict rollback or chart-context mismatch cases. Their existing focused
tests passed in exact-SHA CI. All six Compose containers were gracefully
stopped and verified exited by identity and project/service label; the
volume, images and evidence were retained. No other stack was restarted
or removed.
