# Tasks

## 1. Reproducible input

- [x] 1.1 Preserve the pinned archive test and share its checks with local preparation. Reject bad checksum, gap, duplicate, non-final or invalid OHLCV inputs before writing. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [x] 1.2 Add isolated transactional preparation and prove two imports yield the same 25,920 BTCUSDT 5m bars and canonical hash. Prove conflict rollback and an unchanged live minute cursor. Required checks — `Analyze Code / integration`.
- [x] 1.3 Document the preparation command and reproduce clean setup from an empty demo volume. Record an incomplete-range rejection and successful short and full-range experiment requests. Required checks — `Analyze Code / docs`, `Analyze Code / integration`.

## 2. Browser run

- [x] 2.1 Reproduce the missing forced exit with a failing chart test. Anchor the final exit correctly without changing its recorded time or reversal behavior and test context mismatch in both chart paths. Required checks — `Analyze Code / build`, `Analyze Code / web`.
- [x] 2.2 After packaged routing is available, record four independent live panels, a definition edit and a repeatable 11-candidate search with the same seed and version IDs. Required checks — `Analyze Code / web`, `Analyze Code / integration`.
- [x] 2.3 Show pause/resume, live Top-K refresh, eligibility exclusions, selected trade details and original-version replay in the packaged UI. Attach same-run IDs and keyboard and theme checks. Required checks — `Analyze Code / web`, `Analyze Code / integration`.
- [x] 2.4 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / lint`, `Analyze Code / integration`, `Analyze Code / docs`.
