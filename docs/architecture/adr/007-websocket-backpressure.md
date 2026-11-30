# ADR-007: WebSocket delivery and bounded client buffers

Why live delivery needs bounded client queues and reconnect handling; this is a design decision, not implemented behavior.

The live-chart sequence shows why fan-out and reconnect behavior need bounded client buffers.

![Proposed process view 1 diagram](../../artifacts/archify/process/process-view-1.png)

[Editable Archify source](../../artifacts/archify/process/process-view-1.json) | [Interactive view](../../artifacts/archify/process/process-view-1.html)

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** The browser uses one WebSocket connection with topic subscriptions. The API hub fans out live candles and UI-visible changes; each client has bounded buffering and slow-client conflation/drop. Initial state and recovery use REST/refetch.

**Why and when:** The four charts require updates without page reload or repeated price polling. Bounded buffers prevent one slow browser from consuming unbounded API memory. Independent chart requests and visible stale state remain required.

**Consequences:** An open-candle intermediate update may be skipped for a slow client. Final candle identity and the market spec's duplicate and timing requirements still need tests. Queue size, conflation key and disconnect policy are not specified. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [dashboard spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md), [market spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md).
