# Proposal

## Why

Current strategy and search seams exist, but indicator dispatch and durable search still name concrete implementations. The course's substitution questions need an end-to-end, replayable proof rather than another mock-only registry test.

## What Changes

- Register a MACD strategy with declared indicator inputs and reject unsupported inputs before execution; exercise a second recorded-format market adapter without changing engine or browser logic.
- Resolve a pinned, indexed candidate source by algorithm identity and version; freeze eligible definitions, seed and cursor for resume, with no implicit fallback.
- Extend experiment provenance with enough immutable inputs to reproduce accepted results in the current arithmetic regime.
- Keep random search and old experiments readable. No user-uploaded code, live second exchange, Decimal rewrite, chart overlay, unrelated refactors or dependency upgrades.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `strategy-engine`: declared indicator inputs and the MACD extension.
- `strategy-search`: versioned indexed source and rejected incompatible resume.
- `backtesting`: complete replay lineage for new experiments.
- `market-data`: recorded-format adapter normalization parity and validation.

## Impact

Strategy registration/indicator dispatch, search orchestration, experiment storage, market adapter tests and dependency guards. Schema/public registration shape requires separate implementation approval before coding. Evidence: `Analyze Code / lint`, `unit`, `integration`. Depends on #64's baseline substitution tests; does not replace them.
