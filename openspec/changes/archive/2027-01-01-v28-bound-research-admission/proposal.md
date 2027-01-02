# Proposal

## Why

A recognized owner can still repeat submissions after timeouts or monopolize finite workers. Accepted work needs durable deduplication and bounded, fair admission without changing the existing evaluation order or stop rules.

## What Changes

- Make search acceptance and its idempotency receipt atomic per owner/command/key and detect changed-payload conflicts.
- Apply per-owner and global admission, read and work budgets; surface rejections and retry guidance before expensive work, and prevent indefinite starvation.
- Preserve the current bounded search/lease/fenced completion semantics.
- No Redis command authority, unbounded queues, speculative scheduler framework, score changes, cleanup or unrelated upgrades.

## Capabilities

### New Capabilities

- `research-admission`: durable idempotency, owner-aware quotas and fair dispatch.

### Modified Capabilities

None.

## Impact

Future PostgreSQL receipt/admission records, search route and queue dispatch; depends on ownership. `Analyze Code / integration`, `unit`, `lint` and `build` verify later behavior. Budget figures in ADR-010 are illustrative until separately measured and approved.
