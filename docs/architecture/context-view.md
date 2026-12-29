# C4 level 1 — system context

**Purpose:** show the proposed system boundary and external information sources. [Source requirements](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/proposal.md) and [use cases](../design/use-case-diagram.md).

The context view identifies the researcher, the lab boundary, and the two external data sources. The original Mermaid block below retains the exact edge labels.

![Proposed researcher and external provider boundary](../artifacts/archify/structure/context-view.png)

[Explore context view](../artifacts/archify/structure/context-view.html) | [Archify source](../artifacts/archify/structure/context-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  User["Researcher / single dashboard user"] -->|"Selects contexts and strategies; reviews results"| Lab["Crypto Strategy Lab\nLive charts, experiments, rankings, news sentiment"]
  Lab -->|"Historical HTTP and live WebSocket market data"| Binance["Binance market data"]
  Lab -->|"Fetches configured English RSS feed"| News["News provider, not selected"]
```

</details>

The user is the only product actor. Binance supplies live market data; the [worker](../../backend/src/lab/worker.py) collects configured RSS sources and can use a hosted Gemini analyzer when configured. The original Mermaid's “provider, not selected” label is historical design text, **not** the present runtime inventory. No browser-to-Binance call, exchange order execution, user account or independent sentiment service is implemented. Arrow labels state the initiating interaction; responses return in the opposite direction. Source: [market data](../../openspec/specs/market-data/spec.md), [news sentiment](../../openspec/specs/news-sentiment/spec.md), [ADR-005](adr/005-sentiment.md).

**V2.8 target overlay (not the diagram or shipped product):** add an external OIDC issuer as a trust boundary, multiple individually identified researchers with *private* research records, and a constrained operator for health/legacy attribution. Keep Binance and news as shared untrusted providers and the trusted local demo as a separate loopback-only mode. [Security target](security-v2-8.md) defines what must pass before any multi-user exposure; adding a user actor to a diagram does not satisfy that gate.
