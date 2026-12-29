# Crypto Strategy Lab | Plan for a 100-point defense

**Current release status (27 December 2026):** The following plan preserves its dated 23 December diagnostic and proposed delivery order; its opening “first fix” and P0 descriptions are historical, not a statement that the packaged web app remains broken. For current runtime/evidence boundaries and the eight §40 answers, use the [release evidence map](architecture/defense-evidence.md), [recorded-source benchmarks](operations/pre-v2-benchmark.md), and linked issue checklists. The #64 independent clean-setup/full-defense rehearsal is still pending; no grade or general capacity is asserted.

**First fix the packaged web app.** A reviewer following the Docker setup can open the dashboard and still be unable to create a strategy or start a search. Next, prove a complete run from a fresh database, connect real sentiment inference, and rehearse the architecture changes and failure scenarios the lecturer can request.

**Planning baseline, 23 December 2026.** Local HEAD and fetched `origin/main` both point to [16f239c](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/commit/16f239cfdd3e6706b7628dfd84d9d7f37985b9ed). The earlier 30/100 estimate covered scaffold commit `7690f9f` and is obsolete. The current implementation includes all four technical strategies, composite logic, historical simulation, evaluation, durable search, rankings, charts and stored news reads. The bootstrap change is archived. The [current specifications](../openspec/specs/) and [architecture decisions](architecture/adr/README.md) govern follow-up work.

The [course brief](proposal/Crypto%20Strategy%20Lab%20%E2%80%93%20Reference.pdf) matches the original in `../sources/` byte for byte. Sections 32, 37, 40–45 and 47 guide this plan. Section 46 offers a demo sequence. The course gives no numerical final-project weighting in that brief. **100/100 is a target for the team's own review. The lecturer determines the grade.** All work below is proposed. No future check is recorded as passed.

## How to score the submission

Use the same five categories as the earlier assessment. Award points for the specified evidence on the selected submission commit. Give partial credit only for demonstrated subcriteria. Record missing evidence explicitly. A broken mandatory MVP flow blocks a full-score claim regardless of optional extensions.

| Category | Points | Allocation and evidence for full credit |
|---|---:|---|
| Architecture | 25 | 6 for clear responsibility and data ownership, 6 for a strategy extension, 5 for swapping the generator, 4 for swapping the market provider, 4 for justified scale and failure boundaries. Show dependency tests, focused diffs and the working downstream flows. |
| Algorithms | 20 | 5 for four indicators and combination policies, 6 for execution and costs, 5 for independently checked metrics and ordering, 4 for deterministic, finite, duplicate-free search. Show expected and observed values. |
| Integrated MVP | 25 | 6 for Binance and four independently controlled live charts, 5 for creating and combining definitions, 5 for backtest results and chart markers, 4 for search and live Top-K, 5 for collection through stored ML classification in News. Demonstrate through the packaged browser app. |
| Engineering | 20 | 5 for crash recovery and idempotency, 5 for replay and input integrity, 4 for measured load and bounded work, 3 for observable failure isolation, 3 for clean builds and regression checks. Preserve logs, counts and timings. |
| Submission and defense | 10 | 3 for independently repeatable setup and demo, 3 for accurate views and ADRs, 4 for the live defense and traceable answers to all eight questions in §40. |
| **Total** | **100** | **Review each claim against the same release candidate.** |

The core MVP uses one search method and four required metrics. The project's own specifications also cover simulated shorts, weighted combinations, extra metrics and point-in-time sentiment. Preserve those commitments. The example weighting formula in §14, advanced optimization, new exchanges, dedicated brokers and cloud scale are optional under the brief. No points depend on profitability or technology count.

## Delivery order and ownership

### OpenSpec tracking

Use the linked change for implementation details and keep its task file and issue checklist synchronized. Each issue records the checks and runtime evidence needed for closure. The verification change uses the existing specifications without adding product requirements.

| Plan scope | OpenSpec tasks | GitHub issue | Dependency |
|---|---|---|---|
| P0.1 | [Issue #61 and its OpenSpec tasks](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/61) | [#61](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/61) | Start here |
| P0.2–P0.3 | [Issue #62 and its OpenSpec tasks](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/62) | [#62](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/62) | Prepare data in parallel, then use #61 for browser acceptance |
| P0.4 | [Issue #63 and its OpenSpec tasks](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63) | [#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63) | Resolve packaging approval before adding the model runtime |
| P1.1–P1.3 and P2 | [Issue #64 and its OpenSpec tasks](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64) | [#64](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64) | Start numerical checks early. Rehearse after #61–#63 have passed acceptance |

### Delivery sequence

The roles below are proposed responsibilities. Names and dates remain unassigned. Each row ends in a result another teammate can verify. Work on the same release candidate throughout a rehearsal.

| Order | Lead role | Work and dependencies | Exit condition | Required Analyze Code jobs for affected work |
|---|---|---|---|---|
| P0.1 | Web + API | Repair packaged routing first | Browser creates definitions, experiments and runs through the web origin | `web`, `build`, `integration` |
| P0.2 | Market + data | Prepare a repeatable empty-database start in parallel with P0.1 | Live and historical inputs are available without hand-editing tables | `unit`, `integration`, `docs` |
| P0.3 | Research UI + engine | Join P0.1 and P0.2 into one golden run | A reviewer reaches a ranked result and verifies its trades on the chart | `web`, `integration`, `build` |
| P0.4 | News + ML | Resolve deferred packaging early, then join P0.3 | At least one real item passes collection, storage, model inference and UI readback | `unit`, `integration`, `build`, `web` |
| P1.1 | Engine + independent reviewer | Verify the math and replay alongside P0 | Fixed expected values and replays agree, including negative cases | `unit`, `integration` |
| P1.2 | Architecture + capability owners | Use the P0 run to prove substitution | Strategy, generator and provider changes have bounded diffs and passing downstream tests | `lint`, `unit`, `integration`, `web` |
| P1.3 | Platform + QA | Exercise failures and measure load after correctness | Demonstrated recovery, isolation and bounded resource use | `integration`, `unit`, `web` |
| P2 | Release lead + second operator | Freeze after P0 and P1, then rehearse | Independent setup, full demo, current evidence and eight defensible answers | All seven, including `spec` and `docs` |

Use this as a prioritization guide. For implementation, split each change into reviewable tasks under [the repository workflow](../openspec/github-issues.md). Keep the OpenSpec task file and issue aligned. Leave archived history intact. Write failing behavioral tests first. Obtain the required decisions for new behavior, model dependencies, configuration, schema, workflows or material UI changes before implementing them. Use the [approved Light/Dark UI](design/approvals.md) for existing flows.

## P0.1 · Make the packaged app usable

The [Backtest view](../web/src/components/Backtest.tsx) and [Discovery view](../web/src/components/Discovery.tsx) call same-origin endpoints. [Vite](../web/vite.config.ts) forwards the API prefix during development. The [web image](../web/Dockerfile) starts [server.mjs](../web/server.mjs), which uses a narrower allowlist. A local routing probe against this server used a loopback HTTP responder that always returned 204. It isolated forwarding from API behavior.

| Browser request under `/api` | Observed proxy result | Required proof with real FastAPI and PostgreSQL |
|---|---|---|
| GET `/candles`, GET `/leaderboard` | 204 from responder | Preserve query parameters and read the selected context |
| GET `/strategies`, GET `/strategy-definitions` | 404 | Load four technical schemas and the persisted library |
| POST `/strategy-definitions` | 405 | Create a valid version, read it back and surface validation errors |
| GET and POST `/experiments` | 404 and 405 | Create an experiment and find it under Runs in range |
| POST `/search-runs`, GET `/search-runs/{id}` | 405 and 404 | Receive 202 with a run ID and observe progress for that ID |
| POST `/search-runs/{id}/pause` and `/resume` | 405 | Pause and resume the same run without losing progress |

1. Turn this matrix into regression tests against the packaged server. Use actual valid IDs for the integration run. Include JSON content type and body, query strings, upstream validation errors, unavailable API, timeouts, cancellation and unsupported methods. Continue rejecting unrelated routes. Preserve WebSocket upgrades and trace page reads.
2. Compare the partial experiment-forwarding work on `origin/dev` at `e4930d5` with main. Reuse compatible tests after review. Dev's change alone does not cover the workbench routes. Avoid importing unrelated deployment and UI changes.
3. Exercise the shipped image via the same host and port used by the browser. A root-page smoke check can pass while every write fails. Make the test fail if a browser action succeeds only through the Vite proxy or direct API port. Keep the proxy timeout bounded and measure standalone backtest latency before choosing a budget.

## P0.2 · Make fresh data reproducible

The [market service](../backend/src/lab/market/service.py) begins recovery from the current four-hour interval when it has no previous closed minute. The history endpoint reads stored candles. A new database therefore needs a deliberate way to populate a useful historical range.

1. On a disposable database, record the earliest and latest final candle per symbol and timeframe. Verify that an empty or incomplete range is explained and cannot produce a misleading experiment. Confirm the UI's inclusive last candle open matches the server's UTC range.
2. Reuse the [real-data acceptance record](design/review/historical-overlay-trace-acceptance.md) and [archive verifier](../backend/tests/integration/test_binance_trace_acceptance.py). The reference range is BTCUSDT 5m, 2026-01-01 00:00 through 2026-03-31 23:55 UTC, with 25,920 final candles. Verify archive checksums, spacing, OHLCV, unique keys and the canonical dataset hash. Run the import twice and compare counts and hashes.
3. Provide an approved, bounded data preparation path that persists the range for the demo. Verify it from a clean volume. Keep historical preparation separate from live ingestion so the historical horizon does not trigger an unintended multi-month live catch-up. Confirm a real recent final candle also appears.
4. Prove a short full-day interval first, then the full range through the public experiment endpoint. The old 90-day trace acceptance inserted the experiment via a repository. It establishes trace behavior only. Record a skipped archive test as skipped when `BINANCE_ARCHIVE_DIR` is absent.

## P0.3 · Demonstrate one complete research run

Run this script in the packaged UI with a fresh browser profile. Capture one continuous recording and the corresponding network log with sensitive headers removed. Match the same IDs across the browser, database and worker logs.

1. **Realtime.** Show four BTCUSDT panels at 5m, 15m, 1h and 4h. Switch just one to ETHUSDT 1m. Verify the other three retain their choices and live subscriptions. Confirm OHLCV, a changing open candle and a final update. Measure the [five-second publication requirement](../openspec/specs/market-data/spec.md) from source close event to publication. Record browser receipt separately.
2. **Definitions.** In Discovery, save MA 8/21, RSI 14 with thresholds 30/70, Bollinger 20 with multiplier 2, and support/resistance lookback 20. Save their distinct IDs and versions. Run one standalone backtest first. Verify its submitted input, stored range, costs and result survive refresh.
3. **Combination and search.** Select one version per strategy, the same historical range, seed 42 and maximum 11 candidates. Four distinct definitions yield six pairs, four triples and one quadruple. Without an earlier stop, expect all 11 unique member sets. Verify membership and pinned versions, not just the count. Repeat with the same IDs and seed, then compare the ordered sequence. Run pause/resume separately on a sufficiently long workload.
4. **Ranking.** Watch a newly eligible result appear without reload. Match the run, dataset and timeframe. Top-K defaults to 10 and can be smaller because of eligibility. Preflight a real range with at least one eligible result and retain all outcomes. Open Runs in range to explain any excluded entries. For a crowded context, prove that a higher-scoring entry displaces the last one.
5. **Visualization.** Select a result, inspect its parameters, open a trade, and match BUY/SELL decisions with entry/exit times and prices. Show that switching context suppresses unrelated overlays. Check a reversal and the final forced exit. The [engine](../backend/src/lab/backtest/engine.py) timestamps the latter at the final bar's close, while the standalone chart looks for an exact candle-open timestamp. Reproduce the potential missing marker. Map it to the containing final bar for display while preserving the true execution time in details. Test both chart paths.
6. **Replay.** Change an MA parameter to create a new version. Reopen the original result and demonstrate the original definition, version, hash, trades and metrics. Repeat in the other theme and keyboard-navigate the main actions. Verify loading, empty, invalid-range, stale and retry states.

## P0.4 · Close the news and ML evidence gap

[Issue #1](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/1) records completed news tasks and a separate inference-packaging deferral. The [metadata tool](design/review/sec-external-tool-local.md), [collection and classification services](../backend/src/lab/news/service.py), [analyzer adapters](../backend/src/lab/news/analyzer.py) and stored reads are distinct pieces. The inspected worker handles search and traces. A complete runtime collection-to-inference path still needs proof.

1. **Decide packaging early.** Review the deferred model runtime, assets and resource budget against [ADR-005](architecture/adr/005-sentiment.md). Propose a bounded worker invocation using the existing services and pinned local model. Obtain approval for any required dependencies or configuration. Verify cold start, model revision, memory and inference time on the demo machine.
2. **Follow one real article.** Use the approved provider and retention rules. Record publication, first crawl, canonical ID, related coin, normalized record and deduplication after a second collection. Confirm the record reaches the same store that the News API reads. A metadata-only insert count proves neither classification nor visibility.
3. **Classify and read back.** Show model and mapping versions, label, confidence, signed score and stored timestamp. Verify neutral score zero, distribution denominators and separate unclassified count. Reconcile with the News list and reader. If the current BTC hour is empty, demonstrate the honest empty state and use timestamped historical evidence for the classified item. Never retime an article or label fixed test probabilities as model output.
4. **Protect history.** At decision time T, exclude future publications, late crawls and items outside the specified window. Verify a stable input hash on replay and a changed hash for a changed eligible set. Resolve the exact window boundary against the [news specification](../openspec/specs/news-sentiment/spec.md) before changing behavior. Disable the feed and model separately. Existing history stays readable, failed classifications remain unclassified, and technical chart and backtest flows continue.
5. **Demonstrate the model boundary.** Swap the analyzer behind its existing port with a deterministic contract fixture. Confirm consumers still understand the normalized output. For the optional §46 sentiment composite, first prove end-to-end registration and delivery of the historical snapshot to the strategy. The default [registry](../backend/src/lab/strategy/registry.py) currently lists four technical types. A standalone sentiment strategy unit test cannot establish selectable search integration.

## P1.1 · Make each numerical claim independently checkable

Use the existing [unit](../backend/tests/unit/) and [PostgreSQL integration](../backend/tests/integration/) suites. First map these examples to current coverage, adding only missing cases. Calculate expected values independently of the application. Keep integer counts, signal types, timestamps and IDs exact. For floating-point values, document tolerances and compare before UI rounding.

| Check | Input and expected result |
|---|---|
| Four strategies | Compare [direct calculations](../backend/src/lab/strategy/builtins.py) to [cached indicators](../backend/src/lab/backtest/indicators.py) on every prefix. Test insufficient history, flat prices, threshold equality, a gap and a breakout. MA uses the relative position of the two averages. Support/resistance uses prior highs and lows, excluding the current bar. |
| Combination | BUY, BUY, HOLD gives BUY under strict majority. BUY, SELL gives HOLD. Weighted BUY, SELL, BUY with weights 0.2, 0.3, 0.5 yields 0.4 and BUY at threshold 0.3. Exactly ±0.3 yields HOLD with symmetric thresholds. The current durable search uses majority. Demonstrate weighted policy separately. |
| Execution | Start at 1,000 with zero costs. After a BUY at close, enter at the next open of 100 for 10 units. Reverse at a later open of 110, realizing +100. The new short is 10 units. Force-close at 99 for +110. Expect 1,210 equity, +210 net P&L, 21% return, two closed trades and 100% wins. Repeated same-side signals cannot add a position. |
| Trading costs | On a separate one-trade fixture with entry and exit both at 100, initial equity 1,000, fee 10 basis points per side and zero slippage, expect total fees 2 and final equity 998. Then test adverse entry and exit slippage in both directions. Changing a future candle must leave all earlier decisions unchanged. |
| Evaluation | Equity 1,000 → 1,200 → 900 → 1,100 has 25% maximum drawdown from 1,200 to 900. Verify the open-position equity path as well as closed trades. No trades yields zero core metrics and null profit factor and Sharpe. The profitable reversal example has no loss, so its null profit factor excludes it from the board. |
| Ranking | For an otherwise eligible row with return 20%, win rate 60% and maximum drawdown 10%, [the default formula](../backend/src/lab/leaderboard/ranking.py) gives 100 × (0.5 × 0.6 + 0.2 × 0.6 + 0.3 × 0.8) = **66**. Break ties by higher return, lower drawdown, earlier completion, then stable ID. Re-rank stored metrics without rerunning trades. |
| Stop conditions | Reject an unbounded run, an out-of-range seed and fewer than two eligible strategies. Exercise candidate, active-time and no-improvement limits independently. Verify the exact reason and that an unfinished timed-out candidate produces no experiment. A domain failure increments its count once and leaves other candidates runnable. |

**One decision deserves explicit review.** [Durable search](../backend/src/lab/search/orchestration.py) passes total return to progress tracking while the board uses a composite score. Construct a case where return rises and the board score falls. Confirm which objective should reset the no-improvement counter, document the choice and test it. Changing the objective requires a specification decision. A search can improve one measure while the other declines.

**Replay acceptance.** Record symbol, timeframe, UTC bounds, dataset hash, strategy IDs and versions, parameters, combination policy, capital, costs, seed, engine version, packaged source revision and Git SHA. The [source revision](../backend/src/lab/backtest/experiments.py) hashes package files and differs from a Git commit identifier. Preserve both. Compare ordered trades and all seven metrics on replay, excluding new run IDs and wall-clock metadata. Change one candle in a disposable copy. Expect a different hash for a new experiment and `dataset_changed` for a resumed run pinned to the old input. Preserve the original record.

### Issue #64 P1.1–P1.4 baseline evidence

The Task 4 tests were run in the `csl64baseline` disposable PostgreSQL Compose project on the Linux Docker engine. The source base was `f763795ccd0e8fbb2435b6e3f3c1b1affa7f907e`; Task 4 test edits were still in the worktree, so this is not a release revision. Product code, schema, API, dependencies and UI were unchanged.

Finite-search coverage pins the `max_candidates`, `max_duration` and `no_improvement` stop reasons, rejects a boolean seed and insufficient eligible definitions, and checks that seeded index lookup matches the unique ordered 11-candidate generation. Domain candidate failures remain recorded without stopping later work.

The persisted score-divergence fixture uses candidate A with total return 0.20, win rate 0.60 and drawdown 0.10, giving composite score `100 × (0.60 × 0.5 + 0.60 × 0.2 + 0.80 × 0.3) = 66`. Candidate B has higher total return 0.30, but win rate 0.20 and drawdown 0.50, giving `100 × (0.65 × 0.5 + 0.20 × 0.2 + 0 × 0.3) = 36.5`. PostgreSQL-backed assertions show search `best_score` is 0.30, while the leaderboard orders A before B with scores 66 and 36.5. This preserves total return as the search stop objective; it does not redefine the leaderboard formula.

The replay fixture submits seed 17 and a three-candidate limit over eight final BTCUSDT 1m candles with closes 100, 110, 120, 110, 100, 110, 120 and 110. The real search step and candidate orchestration persist one composite experiment. After reconnect, the test compares pinned inputs, strategy versions, ordered trade sides/times/reasons, trade numerics and all seven metrics. Trade and floating metric comparisons use `1e-12` relative and absolute tolerances; counts, identities, timestamps, ordering and reasons are exact. Replaying the unchanged candles agrees. Raising the first candle close by 1 changes the dataset hash; resuming fails with `dataset_changed`, creates no second experiment, and leaves the first experiment snapshot unchanged.

Local verification on the Task 4 worktree:

| Gate | Result |
|---|---|
| `gmake spec` | Passed: 8 specs and 16 changes validated. |
| `gmake lint` | Backend Ruff, formatting and import-contract checks passed; the aggregate gate failed in web Vitest (121 passed, 3 failed). |
| `gmake typecheck` | Passed. |
| `gmake security` | Passed: zero HIGH/CRITICAL vulnerability findings; Trivy showed `-` in the secrets column for both lockfiles. |
| `gmake unit` | Passed: 262 tests. |
| `gmake integration` | Blocked before the integration command by the web-image build dependency. A direct PostgreSQL-backed run excluding the unavailable web smoke test reported 106 passed, 3 skipped, 1 deselected and 2 failed. `test_trace_child_database_stall_fails_readiness_while_liveness_stays_up` failed again alone (1 failed); `test_worker_publishes_complete_immutable_trace_pages` passed alone (1 passed). |
| `gmake build` | Failed in web Vitest: 7 failed, 117 passed of 124. Failures were two App timeouts, a missing `Historical` assertion, a server response-bound assertion, and Backtest, ChartPanel trace and Discovery timeouts. |
| `gmake web` | Failed in web Vitest: 6 failed, 118 passed of 124. Failures were an App timeout, a missing `Historical` assertion, a server write-bound assertion, and Backtest, Discovery and News timeouts. |
| `gmake docs` | Passed: local Markdown links validated in 180 files. |

At the time these local results were recorded, no GitHub Actions run or URL existed because no PR had been opened. Record the PR run and its result in the issue after CI is triggered. The issue and OpenSpec checklists remain unchecked until required Actions checks pass.

The latest local `gmake lint` run failed on `src/App.test.tsx` (stored-trade navigation and selected-trace page loading each timed out at 5 seconds) and `src/server.test.mjs` (`bounds a REST response when the API stalls after its headers`: 8,418 ms against a 7,000 ms bound). An earlier `gmake typecheck` passed; a repeat in this session was interrupted before completion. The three integration skips were reported without individual reasons by the captured short summary; one separate web smoke test was deselected because its web service was unavailable. These failures, skips and the interrupted attempt are disclosed rather than treated as passing evidence.

## P1.2 · Answer the eight architecture questions with evidence

Use the following table as the oral-defense index for §40. For every substitution, keep the original implementation available, record the changed files and run the same downstream regression suite. A reviewer should be able to see where each change stops.

| Lecturer's question | Demonstration | Evidence to retain |
|---|---|---|
| 1. How does MACD enter the system? | Introduce a small test implementation and parameter schema through the existing registry. Verify it appears in the catalog, can be versioned, combined, run and inspected. Check the indicator cache's type-specific branches and the trace path. A missing optional overlay must be disclosed. | Diff, catalog response, known signals and result. Flag any required controller, business UI, evaluator or ranking edits. |
| 2. Can the generator change? | Exercise a deterministic alternate generator on the durable path. The [service protocol](../backend/src/lab/search/service.py) covers iteration, while the API and orchestrator construct the random generator directly. Prove indexed continuation after restart and identical handling of a shared candidate. If blocked, propose the smallest approved change at those construction sites. | Two ordered candidate lists, saved resume index, shared-candidate metrics, unchanged backtester, evaluator and ranker. |
| 3. Can another provider replace Binance? | Feed a second recorded format through the existing market source boundary. Normalize timestamps, volume and finality. Compare canonical candles, aggregation, browser payloads and an identical backtest. | Provider contract results and unchanged UI. Describe this as a fixture substitution unless a second exchange was actually connected. |
| 4. What changes at 100,000 backtests? | Measure one and several workers on equal workloads. Identify DB, CPU or queue saturation. Explain throughput across independent runs separately from within one run. | P1.3 measurements, bottleneck and next decision. Label any 100,000-run estimate as an extrapolation. |
| 5. Can charts survive news failure? | Fail the feed during chart updates and a technical backtest. | Continuing candle timestamps, completed experiment ID and bounded feed error. |
| 6. Can the model change independently? | Swap the analyzer, preserve output semantics and replay the original snapshot. | Contract results, versions and unchanged technical strategies. |
| 7. What happens when Binance disconnects? | Trigger a controlled gap, reconnect, backfill and replay a duplicate final candle. | Before/after candle keys, gap and duplicate counts, stale-state recovery. |
| 8. Which version made the top result? | Follow rank → experiment → composite children → pinned versions → dataset → trades. Edit a parameter and reopen the old result. | Original and new IDs, hashes, saved inputs and replay comparison. |

## P1.3 · Prove reliability and scalability

Use disposable data for fault injection. Start from [search semantics](../openspec/specs/strategy-search/spec.md), [queue implementation](../backend/src/lab/search/queue.py), [operations requirements](../openspec/specs/operations/spec.md) and the [local runbook](operations/local-runbook.md). Capture the precondition, exact fault, observed state transitions and recovery for every test.

| Trial | Passing observation |
|---|---|
| Stop a worker after claim and before commit | A new worker reclaims eligible work after lease expiry. The previous owner cannot commit a stale result. One logical candidate produces at most one experiment and one progress increment. |
| Request pause during a leased job, then interrupt it | Observe `pause_requested` and `paused`, preserve retry count and backoff, resume from the stored index and exclude paused time. Exhaust the third infrastructure attempt separately and verify terminal failure with no runnable work left. |
| Mix search steps, evaluations and trace builds | Every eligible class gets a turn within a scheduling cycle as capacity becomes available. A waiting search consumes no execution slot. Capture queue age, attempts, duration and terminal counts. |
| Disconnect a feed or slow a browser | Unaffected symbols and other clients continue. A reconnect restores the correct snapshot. Compare final closed keys against the source for zero gaps and duplicates. Show how dropped intermediate updates differ from missing final data. |
| Lose PostgreSQL, then restore it | Readiness reports failure, liveness reflects process state, and recovery restores access to committed experiments. Restore a backup into an isolated database and replay a known result. |
| Lose the model or news provider | Show the bounded failure alongside continuing market updates, successful technical evaluation and an accurate News unavailable or unclassified state. |

### Issue #64 tasks 2.4–2.6 · Local reliability evidence

These checks ran on 2026-12-26 from Git `HEAD` `90c20411785e16f59c4362d9cd9905afb8989a8c`. At the trial, the worktree held two uncommitted test files and task-checklist bookkeeping; this evidence section was added afterward. No product code, schema, dependency, API, UI or CI behavior was changed. The PostgreSQL trial used Compose project `csl64-issue64-recovery-20261226`, a dedicated volume and network (`10.254.0.0/24`), no published ports, generated disposable credentials, an idle local market source and disabled worker news collection. It did not call Binance or touch `csl64baseline`.

The PowerShell variables used by the backend commands were:

```powershell
$tmp = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-reliability-20261226'
$backup = Join-Path $tmp 'issue64-postgres-before-loss.dump'
$args = @('-p', 'csl64-issue64-recovery-20261226',
  '--env-file', (Join-Path $tmp 'disposable-compose.env'),
  '-f', 'docker-compose.yml',
  '-f', (Join-Path $tmp 'no-published-ports.yml'))
```

**2.4 — durable queue recovery and fairness.** The focused command selected `test_reclaimed_candidate_cannot_commit_twice` (three outcomes), `test_candidate_retry_acknowledges_pause_and_preserves_backoff`, `test_exhausted_infrastructure_retries_fail_the_run`, `test_concurrent_dispatch_is_unique_and_round_robin` and `test_shared_dispatcher_cycles_through_trace_and_search_classes`:

```text
docker compose @args --profile tools run --rm --no-deps validator /app/.venv/bin/python -m pytest tests/integration/test_search_queue.py tests/integration/test_trace_api.py -q -p no:cacheprovider -k 'reclaimed_candidate_cannot_commit_twice or candidate_retry_acknowledges_pause_and_preserves_backoff or exhausted_infrastructure_retries_fail_the_run or concurrent_dispatch_is_unique_and_round_robin or shared_dispatcher_cycles_through_trace_and_search_classes'
```

An initial attempt at 11:54:01–11:54:29 UTC ran while this project's background worker was healthy: 6 passed and the shared-dispatcher case failed. The worker log at 11:54:31.700834 UTC showed it had claimed the test's `search_step` job (with intentionally empty limits) and advanced the shared dispatch cursor. This was an external worker racing the fixture, not a production change or a relaxed assertion. With only this isolated worker stopped at 11:55:20–11:55:22 UTC, the same command passed **7 tests, 31 deselected** at 11:55:30–11:55:55 UTC. The worker was restarted at 11:56:09 and healthy by 11:56:25, restart count 0. This matches the repository integration setup: the validator does not depend on the worker because tests drive worker lifecycle themselves.

**2.5 — market-stream and client recovery.** The PostgreSQL-backed `test_live_candles.py` run passed at 11:58:07–11:58:24 UTC. Its JUnit properties recorded source close `2026-12-26T11:58:27.820289+00:00`, matching final-candle receipt `2026-12-26T11:58:27.923959+00:00`, and monotonic publication latency **0.103673 seconds** (under five seconds). The recorded-feed test observed reconnect/backfill, a duplicate source final without duplicate stored/published final keys, the expected provisional updates and a stored BTCUSDT 1m sequence of five ordered candles. It remains a recorded-source fixture, not a real Binance outage. JUnit timestamps are from the container clock; the latency uses one monotonic clock in the test process.

The backend invocations were:

```powershell
docker compose @args --profile tools run --rm --no-deps validator /app/.venv/bin/python -m pytest tests/unit/test_market_websocket.py -q -p no:cacheprovider
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}\evidence:/evidence" validator /app/.venv/bin/python -m pytest tests/integration/test_live_candles.py -q -p no:cacheprovider -o junit_family=legacy --junitxml=/evidence/live-candles.xml
```

The first command passed **4 tests** at 11:57:47–11:57:59 UTC, including a blocked subscriber being closed with code 1013 while a healthy subscriber still received a final candle. The second command passed **1 test** at 11:58:07–11:58:24 UTC. The focused web command
`npm test -- src/App.test.tsx -t 'keeps a chart stale after reconnect until its matching candle arrives|clears stale state only for the matching timeframe after reconnect'`
passed **2 tests, 19 deselected** at 11:58:38–11:59:40 UTC. It ran in the pinned Node image
`node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530`. Its exact invocation was:

```powershell
$repo = (Get-Location).Path.Replace('\', '/')
docker run --rm -v "${repo}/web:/app" -w /app node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 npm test -- src/App.test.tsx -t 'keeps a chart stale after reconnect until its matching candle arrives|clears stale state only for the matching timeframe after reconnect'
```

The UI checks keep stale state until a matching candle arrives and clear only the matching timeframe. `live-candles.xml` is in the approved temporary evidence directory, not the repository.

**2.6 — PostgreSQL loss, restore and replay.** Before the fault, API `/healthz`, `/readyz` and `/metrics` each returned 200 and the worker was healthy with restart count 0. A custom-format `pg_dump` of `crypto_strategy_lab` began at 11:45:28.768 UTC; `pg_restore --list` validated the 52,574-byte archive, SHA-256 `D41DCC939FCDA2F4C4C301C61E59170B6C35575D1BBA1BE90497FFD651B82D23`. At 11:45:59.703–11:46:01.307 UTC, the trial dropped only the disposable application database with `DROP DATABASE crypto_strategy_lab WITH (FORCE)`; the PostgreSQL container itself remained healthy.

The commands used for backup and restore were scoped to the isolated Compose project:

```powershell
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}:/evidence" validator /app/.venv/bin/python /evidence/seed-and-replay.py seed
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}:/evidence" validator /app/.venv/bin/python /evidence/probe-api.py before-loss
docker compose @args exec -T db pg_dump -U postgres -Fc -f /tmp/issue64-postgres-before-loss.dump crypto_strategy_lab
docker cp csl64-issue64-recovery-20261226-db-1:/tmp/issue64-postgres-before-loss.dump $backup
docker compose @args exec -T db pg_restore --list /tmp/issue64-postgres-before-loss.dump
docker compose @args exec -T db psql -U postgres -d postgres -v ON_ERROR_STOP=1 -c 'DROP DATABASE crypto_strategy_lab WITH (FORCE)'
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}:/evidence" validator /app/.venv/bin/python /evidence/probe-api.py database-lost
docker cp $backup csl64-issue64-recovery-20261226-db-1:/tmp/issue64-postgres-before-loss.dump
docker compose @args exec -T db pg_restore -U postgres --create --dbname=postgres --exit-on-error /tmp/issue64-postgres-before-loss.dump
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}:/evidence" validator /app/.venv/bin/python /evidence/probe-api.py restored
docker compose @args exec -T worker python -m lab.worker --check
docker compose @args --profile tools run --rm --no-deps --volume "${tmp}:/evidence" validator /app/.venv/bin/python /evidence/seed-and-replay.py replay e263ccbe-db39-4b8a-b115-49796e414142
```

At the outage probe (11:46:14 UTC), `/healthz` remained 200, `/readyz` returned 503 `not_ready`, and `/metrics` returned 503. The worker entered `starting` with restart count 1 by 11:46:10.611, then was `restarting`/`unhealthy` with count 8 at 11:47:05.608. Its structured logs showed the expected `FATAL: database "crypto_strategy_lab" does not exist` connection failures. The API emitted query-free `request_complete` logs with request IDs `issue64-before-loss-*`, `issue64-database-lost-*` and `issue64-restored-*`, matching the 200/503 transitions.

The backup was restored with `pg_restore --create --dbname=postgres --exit-on-error` from 11:47:22.330–11:47:25.606 UTC. The restored experiment count was 1. The API returned 200 for liveness, readiness and metrics after restore. The worker reached healthy at 11:48:04 UTC, with restart count 9; `python -m lab.worker --check` passed at 11:48:39–11:48:49 UTC. A later full `/metrics` capture at 12:00:07 UTC showed zero queued/running/succeeded/failed jobs, ready-job age, attempts, candidate failures and infrastructure failures for all three classes (`search_step`, `candidate_evaluation`, `trace_build`). Queue metrics were unavailable during the outage because `/metrics` correctly returned 503.

The replay target was experiment `e263ccbe-db39-4b8a-b115-49796e414142`: BTCUSDT 1m, 2026-12-01 00:00–00:04 UTC, dataset hash `4f8b32b05120406c8d2fc2e1d7a4346c563c553b671b1b1b07334810fc672a07`, strategy version 1 with `fast_window=1` and `slow_window=2`, seed 17, engine version 1 and packaged source revision `59d9b3c8636db3d2e90a8e31b13e2b322e40e8a41e509968a1e78477f410ac6f`. The replay at 11:48:58–11:49:09 UTC matched both ordered trades and all stored metrics: two trades and total return `-0.33333333333333337`.

Evidence hashes: `backend/tests/integration/test_live_candles.py` SHA-256 `C8609EA36ED0ABE1488C789EC1F6CC11599085F705BFEB4AB8CA92410C6AE123`; `backend/tests/unit/test_market_websocket.py` SHA-256 `A74C8D5CA94A85ABBCC0C5C584CAB1DAD3F59619C4D127B2D87CD4D02EC34B07`; JUnit `live-candles.xml` SHA-256 `551DB8CAA01CEFC5374A0063FA4D049F61DEDA3F68F05828DE5A953CCD2D37F0`. The temporary replay and health-probe scripts were `seed-and-replay.py` SHA-256 `8E30012B006D89A26ADD2559B50CF9151DD2E1F98A367F4908EBEDAB105B1D60` and `probe-api.py` SHA-256 `92DE0CCE4B6BBF9C979F42D36C588037A4301B9094876C94B29BF6E0B60DCC56`; both and the backup remain under the approved temp directory, not in the repository.

Final sequential confirmation at 12:11–12:14 UTC repeated the task 2.4 selection (**7 passed, 31 deselected**), WebSocket unit tests (**4 passed**), live-candle integration (**1 passed**) and stale-state web tests (**2 passed, 19 deselected**). Focused Ruff lint/format checks passed. The final Markdown link check validated 180 files at 12:15:33–12:15:59 UTC, and `openspec validate "verify-research-release" --type change` reported the change valid. These local checks do not satisfy the Actions gates.

The local full integration target used `docker compose @args --profile tools run --rm validator /app/.venv/bin/python -m pytest tests/integration -q -p no:cacheprovider` and was attempted at 12:01:51 UTC, but Compose failed while building the validator's required web service before pytest started. Its web Vitest build reported **119 passed and 5 failed** (four files: App, Backtest, Discovery and server); the failures were timeouts and the server's 7-second bound. The focused stale-state web tests above passed. This was not a passing local integration gate; tasks 2.4–2.6 were subsequently verified by [Analyze Code run 51963288569](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51963288569) at `9b6dfb04be371682eba93d506787a2894000f48e` and checked in both trackers.

### Measurement protocol

These are proposed experiments. Only limits already stated in the specifications count as existing performance commitments.

The [PRE-V2 issue #64 evidence](operations/pre-v2-benchmark.md) records
packaged queue evaluations, fresh logical database starts, bounded
1,000-candidate repetitions, resource samples, increasing-range
fresh-process trace parity and a browser-visible chart. The historical
input is pinned official Binance 5m data on the original pre-V2
images. All three original one-worker dual-run 1,000-candidate
attempts missed their 1,350-second deadline and remain censored;
three additional fresh-stack one-worker trials completed under
a justified 2,100-second bound. The sealed three-worker dual-run
counterparts completed under 1,350 seconds. Six new small-workload
search trials include 18 browser chart interactions during durable
search, each within its 10-second observation deadline. This does
**not** establish exact per-query PostgreSQL waits, a general scaling
speedup, exchange-close final-candle timing, or recorded final-candle
latency under the 1,440-candle historical standalone load. The separate
recorded synthetic 1m source measures append-to-WebSocket receipt
with a 120-candle standalone backtest. Task completion still requires
the named exact-head Actions checks; none of this is V2 evidence.

1. Use an identical image, dataset, candidate list, CPU and memory budget for each comparison. Record versions, machine, database state and warm-up. Run each scenario at least three times, keeping raw samples and failed attempts. Compare the median throughput and report p95 latency with sample counts.
2. Start with 11 real candidates. Expand to 100 and 1,000 only with enough distinct versions. For four independent strategy IDs with `v` versions each, the eligible space is `(v + 1)^4 − 1 − 4v`. Three versions each give 243 possibilities and five give 1,275. Use valid distinct parameters. Separate a generator-only 10,000-item stress test from runs that actually simulate, evaluate, store and rank every candidate.
3. Compare one versus three workers with one run, then with several independent runs. Measure completed successful evaluations per second, unique committed experiments, failed attempts, oldest ready age, end-to-end duration, peak memory, CPU and database wait time. Include a simultaneous chart session and API read workload. Reconcile requested, completed, failed and remaining work.
4. Inspect the [API](../backend/src/lab/api.py) under a long standalone backtest. It moves the history read off the async loop but invokes simulation inline. The [engine](../backend/src/lab/backtest/engine.py) also copies growing candle histories in its normal path. Compare increasing ranges with and without tracing. Record event-loop responsiveness, final-candle latency, runtime and peak memory. If copies dominate, evaluate a bounded history view with prefix-equivalence and replay tests. If CPU blocks the API, evaluate bounded execution outside the loop while preserving approved contracts.
5. Show the measured limit and the next architectural decision. If extra workers do not improve one run, explain its scheduling dependencies. If PostgreSQL waits dominate, inspect queries and contention first. Consider new infrastructure only after isolating the bottleneck. Keep the [evolution roadmap](architecture/evolution-roadmap.md) scenarios separate from measured capacity.

## P2 · Freeze and rehearse the submission

### Independent setup and verification

Have a second operator start from a clean checkout on Ubuntu or WSL's Linux filesystem with Docker. Follow the [README](../README.md) and [development view](architecture/development-view.md). Use an isolated validation project and a separate fresh demo database. Keep credentials local.

```sh
git rev-parse HEAD
make setup
COMPOSE_PROJECT_NAME=csl-validation HOST_BIND_IP=127.0.0.2 make validate
make up
make status
```

Run P0.2 data preparation before the browser script. Record the actual approved invocation once available. Repeat from an empty demo volume without relying on a developer's previous state. For failures, keep the original output, fix the cause and rerun affected checks plus the full release rehearsal. Use the runbook to revert to the last verified image and compatible database snapshot if needed.

The [baseline run](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/50616924280) passed `spec`, `lint`, `unit`, `integration`, `build`, `web` and `docs` at `16f239c`. Obtain a fresh run for the final SHA. Check skip counts and separately record real-data and model runs. The current `make web` smoke target requests the root page. The proxy failure above explains why browser acceptance remains necessary. Track [Azure verification](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/48) independently if presenting a hosted deployment.

### Proposed ten-minute defense

| Time | Presenter role | Action and visible evidence |
|---|---|---|
| 0–1 min | Architecture | Explain the single-user scope, module ownership, API and worker roles, and why PostgreSQL carries durable jobs. Identify the shared failure point. |
| 1–3 min | Market and UI | Change one of four charts, observe finality and show a controlled reconnect with reconciled candle keys. |
| 3–5 min | Strategy and search | Create a version, combine four definitions, start the seeded run and explain the 11 candidates. Show progress and the stop reason. |
| 5–7 min | Research | Open a ranked result, explain score 66 on the worked example, reconcile a trade and trace the original version after an edit. |
| 7–8 min | News and ML | Follow one collected article to classification, explain the time boundary and demonstrate isolation during failure. |
| 8–10 min | Architecture and QA | Show the extension diff, alternate generator replay, worker recovery and one measured scaling trade-off. Invite a lecturer-selected change. |

Pre-stage the long-running trials and preserve timestamped recordings and logs. If a live dependency is unavailable, disclose it and identify any replay by date, input and commit. Do not report replay as live evidence.

### Final review record

For every scored claim record **requirement, commit, environment, input ID or hash, command or action, expected outcome, observed outcome, evidence link, reviewer and remaining limitation**. Label each result as live, recorded real data, controlled fixture, measured benchmark or proposal. Keep evidence accessible from the submission README and remove secrets from shared logs.

Before submission, reconcile the [architecture hub](architecture/README.md), ADR status and diagrams with the running system. Include system context, component responsibilities, data ownership, live delivery, strategy composition, search/backtest, ranking and news flows. Explain outstanding deferrals. Confirm the README covers installation, launch, data preparation, demo, validation and recovery. A second operator should be able to answer all eight questions from the submitted material.

**Release decision.** Claim the full internal target only when every P0 flow works from clean setup, P1 calculations and recovery trials are reproducible, and P2 evidence matches the submitted commit. If time is short, cut optional cloud demonstrations, extra strategies and new optimizers first. Keep mandatory MVP gaps visible and score only the evidence actually delivered.
