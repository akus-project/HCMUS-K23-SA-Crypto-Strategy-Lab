# Tasks

## 1. Strategy and provider substitution

- [ ] 1.1 Add failing prefix/MACD and unsupported-input fixtures, register declared indicator inputs and MACD, and prove composite/backtest results without engine or ranker edits. Required checks — `Analyze Code / unit`, `Analyze Code / lint`.
- [ ] 1.2 Add a recorded-format market adapter fixture covering UTC units, nullable volume, open-to-final and duplicate keys; verify canonical final hash and invalid-input rejection without core/browser edits. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. Search identity and replay

- [ ] 2.1 Add failing two-source index/seed/resume fixtures, resolve versioned generators without random fallback and preserve old random runs. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 2.2 Add immutable child/dataset/cost/engine/build lineage for new experiments and verify changed-dataset or missing-version resume rejects without overwriting old results. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 2.3 Add a fail-before/pass-after forbidden-import fixture; remove superseded concrete dispatch, temporary probes and dead code; recheck old/new end-to-end replay. Required checks — `Analyze Code / lint`, `Analyze Code / integration`.
