# Deployment view

**Scope:** selected local demo topology only. Azure is a chosen stack name in [config](../../openspec/config.yaml), with no approved Azure resource plan. PR2 supplies pinned backend and web images, a Docker Compose stack, and a value-free environment example. Source: [active design decisions 1, 3, 4, 8](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md).

This view shows the selected local demo topology; it does not specify an Azure deployment.

![Proposed local Docker deployment topology](../artifacts/archify/operations/deployment-view.png)

[Explore deployment view](../artifacts/archify/operations/deployment-view.html) | [Archify source](../artifacts/archify/operations/deployment-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  Browser["User browser: React dashboard"] -->|"HTTP REST / WebSocket"| API["Ubuntu Docker Compose: FastAPI/Uvicorn API\nOne demo instance; live ingester"]
  API -->|"SQL / LISTEN"| DB[("Compose PostgreSQL\nDurable state and jobs")]
  Worker["Compose Python worker\nBounded processes and inference"] -->|"SQL / NOTIFY"| DB
  API -->|"Outbound HTTP + WebSocket"| Binance["Binance"]
  Worker -->|"Outbound HTTPS RSS"| Feed["Configured news feed"]
  Browser -->|"Static assets: host undecided"| Assets["Vite build output"]
```

</details>

The API and worker run from the same backend image with different entrypoints. Compose defines the migration service and health checks; `make setup`, `make up`, and `make validate` provide the local commands. Network egress policy is not separately restricted. PostgreSQL is the shared failure point and queue. Model weights/tokenizer remain a future worker concern; revision, packaging, and license review are open. Credentials must not be committed. This view does not assert HTTPS termination, a public endpoint, an Azure service, or production readiness. [Issue #1](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/1) tracks the remaining capability work.

**V2.8 deployment gate (proposed, no cloud resources created):** keep the existing loopback-only Compose topology for a trusted local demo. A later public deployment must provide authenticated TLS at the edge, permitted redirect/origin lists, network isolation of API/worker/projector/model/PG/Redis, per-role DB grants and Redis ACLs with TLS on cross-zone hops, short-lived workload identity or scoped secret delivery, rotation, and no admin credential in runtime images. Fail closed if the issuer, TLS, storage policy, migration or negative tenant tests are not ready. [#48](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/48) retains Azure deployment ownership and its live evidence gate; it does not authorize an anonymous multi-user endpoint. [ADR-010](adr/010-multi-user-security-proposal.md) defines the security target without changing #48's checklist.
