# ADR-001: Python package with API and worker roles

Why the implemented API and worker run as separate roles from one Python package.

The diagram shows the two roles from one Python package and their shared PostgreSQL boundary.

![Proposed logical view diagram](../../artifacts/archify/structure/logical-view.png)

[Editable Archify source](../../artifacts/archify/structure/logical-view.json) | [Interactive view](../../artifacts/archify/structure/logical-view.html)

**Status:** accepted and implemented locally; Azure deployment remains unverified.

**Context:** The dashboard needs live HTTP/WebSocket delivery while backtests consume CPU. Local FinBERT packaging/inference acceptance remains with [#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63).

**Decision:** One Python package runs FastAPI/Uvicorn as an API role and a separate worker entrypoint from the packaged backend image. The worker bounds process-pool backtests and owns news collection; the API owns live ingestion. Separately bounded model capacity is a [V2 proposal](../refinement-proposal.md), not current topology.

**Why and when:** One backend language supports the selected numerical/model libraries and keeps realtime work off CPU queues for the MVP. Go plus a Python sidecar adds a second runtime; one process with an in-memory queue loses durable recovery.

**Consequences:** Shared deployment and PostgreSQL coordination. [Recorded-source throughput observations](../../operations/pre-v2-benchmark.md) are workload-specific, not a capacity guarantee. Source: [design](../../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md).
