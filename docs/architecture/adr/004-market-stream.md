# ADR-004: one-minute base candles and WebSocket fan-out

Why the API ingests one-minute candles and derives higher timeframes; historical
storage/retrieval and deterministic aggregation are implemented, while live ingestion
and WebSocket delivery remain pending.

The market flow shows normalization before storage and browser delivery.

![Proposed data flow market diagram](../../artifacts/archify/data/data-flow-market.png)

[Editable Archify source](../../artifacts/archify/data/data-flow-market.json) | [Interactive view](../../artifacts/archify/data/data-flow-market.html)

**Status:** selected in active OpenSpec design; historical storage/retrieval and
aggregation implemented, live stream and recovery pending.

**Decision:** API ingests Binance one-minute candles, normalizes and upserts them, aggregates 5m/15m/1h/4h on write, and fans out live updates over a bounded WebSocket hub. On disconnect it reconnects and backfills gaps.

**Volume contract:** Volume is nullable end-to-end. Missing source volume remains null,
and an aggregate volume is null if any source candle in its interval has null volume.
OHLC values remain required.

**Why and when:** One base source avoids independent timeframe streams drifting and keeps provider formats outside the browser. Per-timeframe source subscriptions multiply state; browser polling would not meet the intended realtime path.

**Consequences:** Extra aggregation writes and one active demo ingester. Stale indication, gap recovery and duplicate suppression require tests. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [market spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md).
