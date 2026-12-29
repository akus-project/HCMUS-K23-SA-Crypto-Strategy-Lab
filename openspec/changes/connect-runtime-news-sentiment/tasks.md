# Tasks

## 1. Collection and model execution

- [x] 1.1 Add failure-first tests and a one-pass operator entrypoint using the approved feed. Verify bounded collection, canonical deduplication, first-seen retention and distinct empty and failure outcomes. Required checks — `Analyze Code / unit`, `Analyze Code / integration`. Evidence — one-pass entrypoint and its unit/PostgreSQL cases in PR #75; [Analyze Code run 51905481550](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51905481550), head `511799e8c41e2644bc23c0a10edd67e94dcdb90d`.
- [ ] 1.2 After packaging approval, build the isolated model runtime with approved pins and local assets. Record revision, attribution, cold-start time and peak memory, and prove missing assets cannot yield a prediction. Required checks — `Analyze Code / build`, `Analyze Code / lint`.
- [ ] 1.3 Connect one bounded pending batch to the real analyzer. Verify stored versioned results, safe counts, unclassified failures and successful retry without duplicate predictions. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. Runtime acceptance

- [x] 2.1 Exercise the as-of window boundaries, late crawls and changed eligible inputs. Demonstrate stable replay hashes and analyzer substitution using the existing contract. Required checks — `Analyze Code / unit`, `Analyze Code / integration`. Evidence — as-of bounds, late-crawl exclusion, replay hash and analyzer substitution in `backend/tests/integration/test_news_as_of_replay.py` (PR #75); [Analyze Code run 51905481550](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51905481550), head `511799e8c41e2644bc23c0a10edd67e94dcdb90d`.
- [ ] 2.2 Record a real article from collection through inference, stored API readback and the corresponding News window. Reconcile confidence, signed score, distribution and unclassified counts. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.3 Document the approved invocation and demonstrate independent feed and model outages during chart updates and a technical backtest. Attach recovery output and evidence of unchanged stored results. Required checks — `Analyze Code / integration`, `Analyze Code / docs`.
- [ ] 2.4 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / lint`, `Analyze Code / integration`, `Analyze Code / docs`.
