# ADR-001: Python package with API and worker roles

Why the API and worker run as separate roles from one Python package; this is a design decision, not implemented behavior.

The diagram shows the two roles from one Python package and their shared PostgreSQL boundary.

![Proposed logical view diagram](../../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../../artifacts/archify/structure/logical-view.json) | [Interactive view](../../artifacts/archify/structure/logical-view.html)

**Status:** selected in active OpenSpec design, 2026-11-29; unimplemented.

**Context:** The dashboard needs live HTTP/WebSocket delivery while backtests and FinBERT inference consume CPU and memory.

**Decision:** One Python package runs FastAPI/Uvicorn as an API role and a separate worker entrypoint from the same planned image. The worker bounds process-pool backtests and inference capacity; the API owns live ingestion.

**Why and when:** One backend language supports the selected numerical/model libraries and keeps realtime work off CPU queues for the MVP. Go plus a Python sidecar adds a second runtime; one process with an in-memory queue loses durable recovery.

**Consequences:** Shared deployment and PostgreSQL coordination; dependency and model size increase startup cost. No throughput result exists. Source: [design](../../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md).
