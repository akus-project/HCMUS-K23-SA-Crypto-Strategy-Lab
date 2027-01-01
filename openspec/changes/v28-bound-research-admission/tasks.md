# Tasks

## 1. Durable admission

- [x] 1.1 Add concurrent same/different-key and before/after-commit failure fixtures, implement owner/command/key receipt with atomic accepted run/job; verify no duplicate or phantom work. Required checks — `Analyze Code / integration`, `Analyze Code / unit`. Evidence — PR #109, [Analyze Code run 53097387488](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53097387488), head `8fcfe9f`.
- [x] 1.2 Enforce separately approved key validity, retention and post-expiry response; verify changed payload conflicts and old run identity is not rebound. Required checks — `Analyze Code / integration`, `Analyze Code / unit`. Evidence — PR #109, [Analyze Code run 53097387488](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53097387488), head `8fcfe9f`.
- [x] 1.3 Enforce approved per-owner/global submission, history, socket and queue budgets before expensive work; verify 429/503 retry semantics and no accepted job disappears. Required checks — `Analyze Code / integration`, `Analyze Code / build`. Evidence — PR #109, [Analyze Code run 53097387488](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53097387488), head `8fcfe9f`.
- [x] 1.4 Add bounded fair ready-owner dispatch without changing indexed acceptance; verify two-owner noisy-load trial, stop/restart and non-starvation on recorded fixtures. Required checks — `Analyze Code / integration`, `Analyze Code / unit`. Evidence — PR #109, [Analyze Code run 53097387488](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53097387488), head `8fcfe9f`.

## 2. Closure

- [x] 2.1 Remove abandoned admission paths, temporary probes and debug output; verify recorded quotas, retry contract and exact-head gates. Required checks — `Analyze Code / lint`, `Analyze Code / docs`, `Analyze Code / build`. Evidence — PR #109, [Analyze Code run 53097387488](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53097387488), head `8fcfe9f`.
