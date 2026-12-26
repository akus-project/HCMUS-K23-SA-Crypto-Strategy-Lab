# Proposal

## Why

The current spec names a sentiment strategy, but the approved architecture target deliberately defers sentiment-dependent historical decisions until genuine versioned inference and no-look-ahead snapshot replay are proven. This is optional work, not a prerequisite for the six core V2 slices.

## What Changes

- Supply a declared point-in-time sentiment input to the existing strategy contract and test threshold/HOLD behavior in backtest and composite search.
- Pin as-of time/window/input hash and model/mapping versions for each accepted sentiment-dependent experiment, excluding unavailable or late-classified input rather than fabricating neutral news.
- Keep technical-only research independent when the feed or classifier is unavailable.
- No new model, live provider, unapproved sentiment optimizer, UI overlay, raw-text injection, unrelated refactor or dependency upgrade.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `news-sentiment`: historical as-of strategy-input availability and no-look-ahead behavior.
- `backtesting`: sentiment snapshot provenance for optional sentiment-dependent experiments.

## Impact

Existing news snapshot/strategy seams, strategy inputs, experiment provenance and deterministic tests. Any schema/public-input change needs approval. Evidence: `Analyze Code / unit`, `integration`, `lint`. Depends on #63 real-model evidence, V2 lineage and V2 isolated model role; never blocks technical-only runs.
