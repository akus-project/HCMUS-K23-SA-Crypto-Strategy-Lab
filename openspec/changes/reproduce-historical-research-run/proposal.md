# Proposal

## Why

A new installation lacks the long historical interval needed for the research demo. Prior 90-day evidence bypassed normal experiment creation, and the final forced exit can fall outside the set of candle-open timestamps.

## What Changes

- Provide repeatable preparation of the pinned BTCUSDT range in an isolated local database and reject bad input without partially populating it.
- Exercise creation, composite search, ranking and replay from the packaged browser. Show final-close exits on the correct bar without altering execution times.
- Deliver the P0.2–P0.3 historical-research milestones from the project plan tracked in issue #64.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `market-data` — Add operator-visible acceptance rules for repeatable historical preparation.
- `realtime-dashboard` — Specify where a terminal exit appears when its close timestamp has no later candle.

## Impact

Local data preparation, trade display and acceptance evidence. No general upload service, new market, trading rule change or unrelated UI work. Verify with Analyze Code / unit, integration, build, web and docs plus the browser record. Unrelated refactors, renames, cleanup and upgrades are excluded.
