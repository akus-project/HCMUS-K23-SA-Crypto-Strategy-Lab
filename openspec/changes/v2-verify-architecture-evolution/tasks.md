# Tasks

## 1. Architecture-specific evidence

- [ ] 1.1 Run frozen A/B candidate trials with actual evaluations and W=1/W=4, one/three workers and two concurrent runs; record three raw trials, identity reconciliation, latency/resource distributions and failed limits. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
- [ ] 1.2 Run burst C with model/feed/projector faults and compare PG-only versus Streams projection, stale/repair duration and independent chart/backtest progress. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 1.3 Record exact host/image/dataset hashes, 100/1,000-read/s results, source/projected provenance and explicit limits of any 100,000/day or 5,000-read/s estimate. Required checks — `Analyze Code / docs`, `Analyze Code / integration`.

## 2. Defense handoff

- [ ] 2.1 Map architecture-specific evidence to seven drivers and eight course questions, link #64 as owner of baseline goldens/final rehearsal, and report omitted trials without claiming a passing architecture. Required checks — `Analyze Code / docs`, `Analyze Code / lint`.
- [ ] 2.2 Restore disposable test state and worker counts, remove temporary fixtures/debug output/dead code and validate evidence links on the submitted revision. Required checks — `Analyze Code / docs`, `Analyze Code / lint` (runs `make security`).
