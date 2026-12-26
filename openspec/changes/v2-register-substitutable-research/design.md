# Design

## Context

Reuse inventory: `backend/src/lab/strategy/registry.py`, `definitions.py`, `resolution.py`, `backend/src/lab/backtest/indicators.py`, `backend/src/lab/search/service.py`, `orchestration.py`, `backend/src/lab/backtest/experiments.py`, `backend/src/lab/market/models.py`, `backend/pyproject.toml`; extend corresponding `backend/tests/unit/test_strategy_engine.py`, `test_search_orchestration.py`, `test_experiments.py`, `test_market_data.py` and existing integration fixtures. See ADR-008 and proposal for the current concrete dispatch gaps.

## Goals / Non-Goals

Prove local, explicit substitutions and immutable replay without a plugin marketplace. Preserve legacy random runs and float accounting. No browser overlay, optimizer, arbitrary provider integration or live model change.

## Decisions

- Use the deployed strategy registry plus a bounded declared indicator-input registry, with validated keys, parameters and warmup. Register MACD locally; resolve per candle prefix. Reject concrete-type dispatch expansion and runtime Python loading: both defeat change locality or trust.
- Use a versioned indexed generator registry around existing `CandidateSource`, with `(run_id,index)` identity, pinned algorithm/seed/eligible version set/cursor and explicit exhaustion. Reject direct random construction and fallback on missing versions: they mask divergent replay.
- Normalize a second *recorded* market format at the adapter seam and compare canonical final keys/hash; reject a live exchange dependency in this slice.
- Extend stored experiment identity with full child versions, selected final-candle hash/range, execution costs, engine version and packaged code digest. A code digest is not a Git SHA. Legacy results retain their existing fields; do not retroactively assert missing provenance.
- Add an executable forbidden-edge fixture to the existing Import Linter contracts. Do not blanket-ban valid persistence orchestration.

## New surface and removal

Proposed new files: a MACD strategy/indicator module, indexed-source registry and focused substitution fixtures; actual module names follow existing packages. New runtime dependencies: none. Public API: a versioned generator identifier for new runs and additive experiment provenance fields, gated on approved schema/API design. Replace concrete indicator keys and direct random construction only after old-run compatibility is proven; retain legacy serial paths. No other deletion.

## Risks / Trade-offs

Legacy lineage missing → label incomplete, never synthesize it. Incorrect prefix warmup → independent golden fixtures. Schema compatibility → forward-compatible migration and old-run readback before activation. Changed source digest on redeploy → replay only with an explicitly matched engine/build.

## Migration Plan

Introduce compatible metadata and guarded registration, test old/new reads, then admit new versioned runs. On rollback stop new admissions, keep old runs readable and retain committed provenance; do not reinterpret older records. Schema/public API changes require explicit approval before implementation.
