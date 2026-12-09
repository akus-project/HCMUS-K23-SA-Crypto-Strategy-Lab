# Open design decisions and resolution gates

This register tracks questions that remain open after reconciling the course MVP,
approved architecture, and capability specs. A deferred decision is a required input to
the named capability; it is not permission for an implementer to choose silently.

## Blocking before repository bootstrap

**None.** PR2 can establish the selected React/TypeScript/Vite and Python/FastAPI
repository skeleton, local Compose development environment, and standard commands without
implementing domain schema or behavior. The selected modular-monolith boundaries, two
runtime roles, PostgreSQL, and the UI v0.2 design direction are documented. Resolve feature-specific
items below before starting their capability tasks. Package/version compatibility must be
verified while selecting dependencies, but does not change the approved architecture.

## Deferred decisions

| Decision | Rationale for deferral | Affected capabilities | Dependencies | Resolution gate |
|---|---|---|---|---|
| Point-in-time sentiment inputs and provenance | Current news uses published time and records model/mapping versions, but does not define the exact historical as-of join or immutable snapshot identity. Without this, a sentiment strategy can see news unavailable at the simulated decision time. | News and sentiment; backtesting when sentiment is used; experiment traceability | Define eligible publication timestamp, snapshot/as-of boundary, late-arriving and corrected items, and recorded source/model/mapping identity. | Approve a falsifiable point-in-time rule and add scenarios to the news and backtesting specs before implementing historical sentiment or sentiment backtests. |
| Null metric eligibility and sorting in rankings | Backtests validly return null profit factor or Sharpe for empty/zero-variance cases; leaderboard currently requires every metric and excludes missing metrics without distinguishing expected nulls from invalid results. | Leaderboard; backtesting metric outputs | Decide whether valid null metrics are rankable, excluded, or sorted last; define no-trade eligibility and distinguish absent/invalid from defined null. | Approve score, tie-break, eligibility, and ascending/descending null sort behavior; update leaderboard scenarios before implementing ranking. |
| Fair scheduling and search starvation | The durable queue and bounded worker pools are selected, but the scheduler policy between backtests, search runs, and inference is not. A search orchestrator waiting while holding capacity could starve other work. | Strategy search; backtesting; news and sentiment; platform queue | Define queue classes/priorities or another fairness rule, reserved/bounded capacity, and whether waiting orchestrators release worker slots. | Approve measurable concurrency/fairness invariants and recovery scenarios before implementing the dispatcher or search orchestration. |
| Initial RSS source and content availability | The design selects one configured English RSS feed but no source, terms, article-content access, or retention policy has been reviewed. | News and sentiment | Select a source with accessible fields and confirm terms/content availability; determine whether feed summaries suffice for classification. | Record source and permitted content/retention in the approved design and test fixtures before implementing the RSS adapter. |
| Sentiment model license and packaged artifact | FinBERT is proposed, but exact model revision, package/model license obligations, attribution, footprint, and redistribution terms are unverified. | News and sentiment; release packaging | Confirm model and tokenizer revision, package/model licenses, redistribution and attribution requirements, and runtime footprint. | Record an approved model artifact and license review in the design/ADR before adding model assets or implementing the analyzer. |
| Azure deployment topology | Azure is named as a target platform, but no Azure service plan, networking, identity, secrets, or cost envelope is approved. Local Docker is the demo environment. | Deployment and operations | Confirm intended deployment audience/environment, available services, network exposure, identity/secrets, and operational constraints. | Approve an Azure deployment view and deployment ADR before writing cloud infrastructure or deployment configuration. |
| Search pause/resume details and experiment traceability | The spec requires pause/resume without repeated completed candidates and preserving stop-condition progress; design mentions a database flag. UI control placement, pause acknowledgment, crash recovery boundaries, and how the full recorded experiment fields are inspected remain incomplete. | Strategy search; leaderboard; realtime/dashboard UI | Define pause state transition and acknowledgment point, handling of in-flight candidates, resume/recovery behavior, and user-visible experiment fields. Preserve the existing UI approval gate for any material mockup changes. | Add observable scenarios for pause request/acknowledgment, in-flight work, restart/resume, and traceability inspection; approve any mockup change before frontend implementation. |
| Search eligibility for one-strategy candidates | Candidate combinations are required, but the minimum number of strategies per candidate is not explicit. | Strategy search; strategy engine | Agree whether the registered strategy set permits a single strategy or requires combinations of two or more. | Add an explicit acceptance scenario before implementing candidate generation. |
| Missing volume contract | Market-data requires OHLCV for returned historical candles while dashboard behavior includes rendering when volume is unavailable; the source and API representation of that state are not defined. | Market data; realtime dashboard | Decide whether missing volume is invalid market data, a nullable field, or a display-only state for live/incomplete candles. | Reconcile the market-data and dashboard scenarios before implementing storage/API contracts. |

## Approval boundaries

- The owner accepted force-closing an open position at the final candle close, applying exit
  costs, and counting it as closed on 2026-11-30. This is reflected in the backtesting
  spec, active design, and [ADR-006](adr/006-backtest-execution.md).
- Python/FastAPI, the two-role modular monolith, PostgreSQL queue, and the local demo
  topology remain the approved baseline. This register does not reopen those choices.
- UI v0.1 remains approved only for the recorded mockup. A material UI change requires
  explicit approval in [approvals.md](../design/approvals.md) before frontend work.
