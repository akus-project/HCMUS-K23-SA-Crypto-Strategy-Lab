# Tasks

## 1. Historical input

- [ ] 1.1 Add failing future-publication, late-crawl and late-classification fixtures; resolve immutable versioned as-of input or explicit unavailable state without neutral substitution. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 1.2 Register the sentiment strategy on the declared input seam and test BUY/SELL/HOLD thresholds, unavailable HOLD and composite/backtest prefix parity. Required checks — `Analyze Code / unit`, `Analyze Code / lint`.

## 2. Replay and opt-in

- [ ] 2.1 Pin T/window/hash, model/mapping and availability in new sentiment-dependent experiment provenance; verify old result and changed-model replay do not silently rebind. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 2.2 Gate optional sentiment-dependent search on approved eligibility/resource limits; verify technical-only search survives feed/model failure and remove temporary probes/dead code. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
