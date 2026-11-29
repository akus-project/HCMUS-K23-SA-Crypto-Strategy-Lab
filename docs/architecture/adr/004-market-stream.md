# ADR-004: one-minute base candles and WebSocket fan-out

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** API ingests Binance one-minute candles, normalizes and upserts them, aggregates 5m/15m/1h/4h on write, and fans out live updates over a bounded WebSocket hub. On disconnect it reconnects and backfills gaps.

**Why and when:** One base source avoids independent timeframe streams drifting and keeps provider formats outside the browser. Per-timeframe source subscriptions multiply state; browser polling would not meet the intended realtime path.

**Consequences:** Extra aggregation writes and one active demo ingester. Stale indication, gap recovery and duplicate suppression require tests. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [market spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md).
