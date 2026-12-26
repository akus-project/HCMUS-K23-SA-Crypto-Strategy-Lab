# Issue 64 Correctness Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Establish independent, reproducible numerical and PostgreSQL-backed replay evidence for #64 tasks 1.1–1.4.

**Architecture:** Extend existing unit and integration tests against unchanged public behavior. Use a uniquely named, disposable Docker Compose project on Ubuntu for database-backed tests. Document independently calculated inputs and expected outputs, exact tested revision, commands, limitations and CI URLs; reconcile both checklists only after required Actions checks pass.

**Tech Stack:** Python 3.12, pytest, psycopg, PostgreSQL, Docker Compose, OpenSpec.

**Spec:** `openspec/changes/verify-research-release/{proposal,design,tasks}.md`; examples in `docs/final-project-plan.md` §P1.1.

## Global Constraints

- No new product behavior, schema, API, dependency, UI or V2 work; seek a separate decision for a reproduced product defect.
- Extend existing test files rather than duplicate existing coverage; calculate fixtures independently and record tolerances.
- Use genuine orchestration for persisted replay and dataset rejection, with disposable database credentials; do not touch other stacks.
- The current durable stop objective is total return; leaderboard score is distinct and must not be changed.
- Required Actions jobs must pass before either the task file or issue checklist is marked done.

## Review Focus

- Short warm-up prefixes should HOLD for all four indicators; check every prefix in task 1.
- Exact weighted thresholds must HOLD on both sides despite binary floating-point representation; task 1.
- A future candle edit must not change earlier decisions or stored trades; task 2.
- Rows with null required metrics must be excluded even when their return is high; task 3.
- A changed candle after a genuine completed candidate must fail resume without altering the original experiment; task 4.

---

### Task 1: Indicator and policy goldens (issue 1.1)

**Files:** Modify `backend/tests/unit/test_strategy_engine.py`, `backend/tests/unit/test_simulation_prefix.py`.

**Interfaces:** `Strategy.analyze(StrategyContext) -> Signal`; `indicator_snapshots(candles, strategy)` supplies per-prefix cached values; `CompositeStrategy(..., WeightedPolicy(...)).analyze(context)`.

- [ ] Add explicit independent prefix tables for MA, RSI, Bollinger and support/resistance, including warm-up, flat prices, exact RSI/Bollinger/support boundary equality, gaps and breakout. Assert direct and cached results separately against the table for every prefix.
- [ ] Add weighted BUY/SELL/BUY `(0.2, 0.3, 0.5)` yielding normalized 0.4 and BUY at 0.3; assert ±0.3 HOLD and majority BUY/BUY/HOLD and BUY/SELL.
- [ ] Run new focused tests fail-first, then make only evidence/test corrections necessary for correct fixtures; run focused unit tests to green.
- [ ] Commit a `test:` change referencing #64.

### Task 2: Execution and cost goldens (issue 1.2)

**Files:** Modify `backend/tests/unit/test_backtest.py`, `backend/tests/unit/test_simulation_prefix.py`.

**Interfaces:** `simulate(candles, strategy, initial_equity=..., fees_bps=..., slippage_bps=...) -> Simulation`; `evaluate(simulation, timeframe="1m") -> Metrics`.

- [ ] Add independent 1,000 → 1,210 reversal fixture: BUY close, next-open long at 100 × 10, repeated BUY without pyramiding, reverse at 110, force-close short at 99; assert two exact trades, UTC times, P&L +100/+110, equity +210, 21% return.
- [ ] Add flat-price 10 bps per-side fees yielding 2 total fees and 998 equity; assert adverse long/short entry and exit slippage using independently derived prices and cash flows.
- [ ] Assert changes to a future bar leave all earlier observed decisions unchanged; fail-first focused tests, then run them green.
- [ ] Commit a `test:` change referencing #64.

### Task 3: Evaluation and persisted ranking (issue 1.3)

**Files:** Modify `backend/tests/unit/test_evaluation.py`, `backend/tests/unit/test_leaderboard.py`, existing leaderboard integration tests under `backend/tests/integration/`.

**Interfaces:** `Metrics` seven fields; `evaluate(Simulation, timeframe=...)`; `score_metrics(metrics)`; `rank_entries(entries, formula=...)`; `LeaderboardRepository.refresh_context(...)` and `.entries(...)`.

- [ ] Add independent equity 1,000 → 1,200 → 900 → 1,100 evaluation fixture (25% drawdown), seven expected metrics including null no-trade behavior; assert pre-rounding float tolerances.
- [ ] Pin score 66 for return .20, win .60, drawdown .10; add null exclusions and stable equal-score tie order through return, drawdown, timestamp and ID.
- [ ] Add PostgreSQL test that refreshes ranking from stored metrics without rerunning trades, then compare stored result with independent expected score and ordering. Run focused tests fail-first and green.
- [ ] Commit a `test:` change referencing #64.

### Task 4: Finite search, real orchestration replay and evidence (issue 1.4)

**Files:** Modify `backend/tests/unit/test_search.py`, `backend/tests/integration/test_search_queue.py`, and `docs/final-project-plan.md`; add replay coverage in `backend/tests/integration/test_search_queue.py`.

**Interfaces:** `PostgresJobQueue.create_run/claim_next/resume/get_run`, `SearchOrchestrator.handle_step/handle_candidate`, `ExperimentRepository.get`, `dataset_hash`, `LeaderboardRepository.entries`.

- [ ] Pin bounded candidate/duration/no-improvement reasons and seed/eligible-count rejection; assert unique ordered candidate indices and domain failure continuation.
- [ ] Construct metrics where candidate B has higher total return but lower ranking score; show persisted `best_score` follows total return and ranking follows composite score. Record the independent values in the existing `docs/final-project-plan.md` evidence section.
- [ ] With real PostgreSQL, submit a seeded search, process real step and candidate via orchestration, persist experiment, capture full input/trade/seven-metric snapshot, close/reopen connections and replay on the same candles. Mutate one disposable candle, resume the run, assert `dataset_changed` with no second experiment and unchanged original record.
- [ ] Run focused tests, then `make spec`, `lint`, `typecheck`, `security`, `unit`, `integration`, `build`, `web`, `docs` sequentially on the isolated Linux Docker stack. Record actual results and limitations in `docs/final-project-plan.md`.
- [ ] Commit scoped evidence and tests with `Refs #64`; push one PR, verify head and required Actions run URLs, then update and re-read both trackers for each verified task. Leave unchecked tasks without passing evidence.

**Self-review:** This plan covers all four issue tasks and the five review-focus cases; it does not authorize product fixes, V2 work or completion by local tests alone.
