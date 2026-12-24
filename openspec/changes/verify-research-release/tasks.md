# Tasks

## 1. Numerical evidence and replay

- [ ] 1.1 Complete independent prefix, warm-up, breakout and threshold tests for all four strategies and both combination policies. Record the weighted 0.4 and boundary HOLD examples. Required checks — `Analyze Code / unit`.
- [ ] 1.2 Verify next-open execution, reversals, force-close, per-side costs, adverse slippage and future-candle isolation. Starting from 1,000, expect final equity of 1,210 for the reversal fixture and 998 after 2 in fees for the flat-price fixture. Required checks — `Analyze Code / unit`.
- [ ] 1.3 Check all seven metrics, 25% drawdown, score 66, null exclusions, stable ties and re-ranking from stored metrics using independent expectations. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 1.4 Verify finite stop reasons and ordered unique generations. Record a divergent total-return and ranking-score case, then replay pinned trades and metrics and reject a changed dataset on resume. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. Architecture and failure evidence

- [ ] 2.1 Demonstrate a registered test strategy through catalog, composition and evaluation. Record changed files, indicator and trace behavior and unchanged downstream boundaries. Required checks — `Analyze Code / unit`, `Analyze Code / lint`, `Analyze Code / web`.
- [ ] 2.2 Show alternate generator continuation through durable orchestration. Compare the same candidate downstream and retain the changed-file list. Keep open if only service-level substitution succeeds. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 2.3 Run a second recorded provider format through normalization and compare candles, aggregation, browser payload and backtest output without UI changes. Required checks — `Analyze Code / unit`, `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.4 Demonstrate lease expiry, stale-owner rejection, paused retry backoff, terminal third-attempt failure and fair dispatch across job classes on disposable PostgreSQL. Required checks — `Analyze Code / integration`.
- [ ] 2.5 Verify disconnect recovery, zero missing or duplicated final candles, the five-second publication rule, slow-client isolation and stale-state recovery. Record timestamps. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.6 Exercise database loss and restore a backup in isolation. Attach worker and API health transitions, queue telemetry, correlated logs and replay of a known result. Required checks — `Analyze Code / integration`.
- [ ] 2.7 Measure equal workloads with one and three workers using the plan’s repeated trials. Report latency, resource use, success and failure counts, chart responsiveness and separate generator-only throughput. Required checks — `Analyze Code / integration`, `Analyze Code / docs`.
- [ ] 2.8 Compare simulation time, peak memory and trade parity with and without tracing on increasing pinned ranges. Separately measure API responsiveness and final-candle latency at idle and during standalone backtests through the packaged app. Attach at least three trials per scenario, sample counts and timeouts. Required checks — `Analyze Code / integration`, `Analyze Code / web`, `Analyze Code / docs`.

## 3. Final defense

- [ ] 3.1 Reconcile the README, architecture views and decision records against runtime behavior. Link evidence for all eight course questions and distinguish measured results, simulations and deferrals. Required checks — `Analyze Code / docs`, `Analyze Code / spec`.
- [ ] 3.2 After P0 and P1 pass, have a second operator rehearse clean setup and the full defense. Record the exact Git revision, all seven job URLs or run link, independent evidence, skipped trials and remaining limitations. Required checks — `Analyze Code / spec`, `Analyze Code / lint`, `Analyze Code / unit`, `Analyze Code / integration`, `Analyze Code / build`, `Analyze Code / web`, `Analyze Code / docs`.
- [ ] 3.3 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / docs`, `Analyze Code / lint`.
