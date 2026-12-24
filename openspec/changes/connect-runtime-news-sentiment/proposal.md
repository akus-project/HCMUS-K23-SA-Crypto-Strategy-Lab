# Proposal

## Why

Stored news reads and a deterministic analyzer leave the deferred runtime model path unproven. Reviewers need a trace from a real provider item to its stored classification.

## What Changes

- Connect bounded collection and classification to a separately invoked worker operation using approved source content and the pinned local model.
- Prove readback, replay boundaries, duplicate handling and continued technical operation on failure. Keep dependency and packaging decisions approval-gated.
- Deliver P0.4 of the [final project plan](../../../docs/final-project-plan.md).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `news-sentiment` — Require a bounded operational run with truthful results and recoverable failures.

## Impact

News runtime, model packaging and evidence only. No new provider, model training, public trigger, live trading, optional sentiment composite or infrastructure migration. Verify with Analyze Code / unit, integration, build and web plus real inference evidence. Unrelated refactors, renames, cleanup and upgrades are excluded.
