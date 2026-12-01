# Security view

**Scope:** trust boundaries and explicit omissions for the proposed single-user demo. The [proposal](../../openspec/changes/bootstrap-crypto-strategy-lab/proposal.md) excludes authentication, multi-user accounts and real-money execution. Pull requests run a read-only CI workflow with secret scanning and high/critical dependency vulnerability scanning over the checked-out workspace; unfixed dependency findings are ignored. This does not make the demo safe for public deployment.

The trust view marks external inputs and the limits of the single-user demo.

![Proposed trust boundaries for external providers and stored data](../artifacts/archify/operations/security-view.png)

[Explore security view](../artifacts/archify/operations/security-view.html) | [Archify source](../artifacts/archify/operations/security-view.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
flowchart LR
  U["Browser / untrusted requests"] -->|"REST + WebSocket input"| A["API boundary: validate symbol, timeframe, range, stop bounds"]
  A -->|"Scoped SQL and job submission"| D[("PostgreSQL: trusted persistence")]
  B["Binance: external data"] -->|"Untrusted market payloads"| A
  F["RSS: external content"] -->|"Untrusted article text and links"| W["Worker normalization / model boundary"]
  W -->|"Stored results"| D
  D -->|"Escaped display data"| U
```

</details>

Validate unsupported symbols/timeframes and invalid ranges before persistence. Bound run duration/candidate counts, WebSocket buffers, provider fetch size and worker capacity to prevent uncontrolled resource use. Treat RSS content and URLs as untrusted display data; do not run user-supplied strategy code. Keep database credentials and provider settings in secret-bearing environment files excluded from Git; commit only a value-free example when implemented. Local Compose separates the `lab_migrator` schema/table owner from runtime `lab_app`; the application role cannot create schema objects or update/delete immutable strategy definitions. SQLAlchemy parameterized access stays in adapters. The design does not choose browser authentication, authorization, TLS termination, network exposure, rate limits, or a production secrets store. Any public deployment would require those choices and a spec change rather than assuming the single-user demo is safe to expose. Sources: [market scope](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [bounded search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [AGENTS](../../AGENTS.md).
