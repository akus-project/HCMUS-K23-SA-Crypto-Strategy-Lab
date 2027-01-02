# Proposal

## Why

Today visible ranks and shadow revisions are keyed by market context, and `/ws` is unauthenticated. In a multi-user environment, both ranking metadata and notification delivery must be private.

## What Changes

- Scope visible/shadow rank, pagination, counts, revision and result lineage to the researcher and context without changing score or ordering.
- Use authenticated one-use short-lived WebSocket tickets, owner-filtered research notifications and authorized REST refetch; keep shared candle payloads free of private data.
- Preserve #80's separate relay/cutover ownership and PostgreSQL result authority; do not require Redis to authorize a read.
- No general notification product, new UI without mockup, cache, re-scoring, cleanup or dependency upgrade.

## Capabilities

### New Capabilities

- `private-result-delivery`: owner-isolated ranking and WebSocket research hints.

### Modified Capabilities

None.

## Impact

Future rank storage/query and WS handshake/subscribe changes; depends on identity and ownership, and coordinates (does not replace) #80. `Analyze Code / integration`, `unit`, `web`, `lint` and `build` prove later behavior.
