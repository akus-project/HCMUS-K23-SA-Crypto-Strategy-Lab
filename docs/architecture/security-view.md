# Security view

**Scope:** trust boundaries and explicit omissions for the shipped single-user demo. The [proposal](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/proposal.md) excludes authentication, multi-user accounts and real-money execution. Pull requests run a read-only CI workflow with secret scanning and high/critical dependency vulnerability scanning over the checked-out workspace; unfixed dependency findings are ignored. This does not make the demo safe for public deployment. [V2.8's target and threat model](security-v2-8.md) and [proposed ADR-010](adr/010-multi-user-security-proposal.md) are **design-only**, not present protections.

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

Validate unsupported symbols/timeframes and invalid ranges before persistence. Bound run duration/candidate counts, WebSocket buffers, provider fetch size and worker capacity to prevent uncontrolled resource use. Treat RSS content and URLs as untrusted display data; do not run user-supplied strategy code. Keep database credentials and provider settings in secret-bearing environment files excluded from Git; commit only a value-free example when implemented. Local Compose separates the `lab_migrator` schema/table owner from runtime `lab_app`; the application role cannot create schema objects or update/delete immutable strategy definitions. SQLAlchemy parameterized access stays in adapters. **Present runtime:** no browser authentication, authorization, TLS termination, rate limiting, owner-scoped data or production secrets store. **Proposed V2.8:** those boundaries are selected in [ADR-010](adr/010-multi-user-security-proposal.md) but require OpenSpec, tests and deployment review before public exposure. Sources: [market scope](../../openspec/specs/market-data/spec.md), [bounded search](../../openspec/specs/strategy-search/spec.md), [AGENTS](../../AGENTS.md).
