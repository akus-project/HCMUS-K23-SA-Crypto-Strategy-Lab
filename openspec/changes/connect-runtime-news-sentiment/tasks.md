# Tasks

## 1. Collection and model execution

- [x] 1.1 Add failure-first tests and a one-pass operator entrypoint using the approved feed. Verify bounded collection, canonical deduplication, first-seen retention and distinct empty and failure outcomes. Required checks — `Analyze Code / unit`, `Analyze Code / integration`. Evidence — `backend/src/lab/news/run_once.py` with 13 unit and 3 PostgreSQL cases; [Analyze Code run 52299396910](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52299396910), head `47d95e85838a3fae16fb69d2ccfdd2349c19cc90` (PR #96).
- [x] 1.2 After packaging approval, build the isolated model runtime with approved pins and local assets. Record revision, attribution, cold-start time and peak memory, and prove missing assets cannot yield a prediction. Required checks — `Analyze Code / build`, `Analyze Code / lint`. Evidence — `docs/operations/sentiment-runtime.md` records the pins, attribution, 418 MB read-only cache and measured 4.47–4.90 s cold start / 710 MiB peak RSS; missing assets raise `OSError` and yield no prediction; [Analyze Code run 52312147893](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52312147893), head `9257783d7591c0dde6b8fe4b28696942245f0f35` (PR #96).
- [ ] 1.3 Connect one bounded pending batch to the real analyzer. Verify stored versioned results, safe counts, unclassified failures and successful retry without duplicate predictions. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. Runtime acceptance

- [ ] 2.1 Exercise the as-of window boundaries, late crawls and changed eligible inputs. Demonstrate stable replay hashes and analyzer substitution using the existing contract. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 2.2 Record a real article from collection through inference, stored API readback and the corresponding News window. Reconcile confidence, signed score, distribution and unclassified counts. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.3 Document the approved invocation and demonstrate independent feed and model outages during chart updates and a technical backtest. Attach recovery output and evidence of unchanged stored results. Required checks — `Analyze Code / integration`, `Analyze Code / docs`.
- [ ] 2.4 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / lint`, `Analyze Code / integration`, `Analyze Code / docs`.
