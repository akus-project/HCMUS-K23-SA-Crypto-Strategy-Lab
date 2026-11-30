# Deployment view

**Scope:** selected local demo topology only. Azure is a chosen stack name in [config](../../openspec/config.yaml), with no approved Azure resource plan. No image, Compose file, or environment currently exists. Source: [active design decisions 1, 3, 4, 8](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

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

The API and worker run from the same planned application image with different entrypoints. A migration step and health checks are planned in the issue, but no exact commands or network policy exist. PostgreSQL is the shared failure point and queue. Model weights/tokenizer must be available at worker startup, with revision pinned; exact packaging path and license review remain open. Credentials must not be committed. This view does not assert HTTPS termination, a public endpoint, an Azure service, or production readiness. [Issue #1](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/1) names proposed Compose services; its checklist is not implementation evidence.
