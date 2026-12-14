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
| Point-in-time sentiment inputs and provenance | Current news uses published time and records model/mapping versions, but does not define the exact historical as-of join or immutable snapshot identity. Without this, a sentiment strategy can see news unavailable at the simulated decision time. | News and sentiment; backtesting when sentiment is used; experiment traceability | Define eligible publication timestamp, snapshot/as-of boundary, late-arriving and corrected items, and recorded source/model/mapping identity. | **Resolved (2026-12-14):** For decision time `T` and lookback window `W`, an item is eligible iff `published_at > T - W`, `published_at <= T`, and `crawled_at <= T`. Items are append-only by `(source, canonical_url)`; duplicates keep the original stored item without mutating history. Each persisted `sentiment_snapshot` records `(coin, as_of_time, window_duration, model_version, score_mapping_version, item_count, score, label, input_hash, created_at)` where `input_hash` is SHA-256 over the sorted `(news_id, model_version, score_mapping_version)` tuples. |
| Initial RSS source and content availability | The design selects one configured English RSS feed but no source, terms, article-content access, or retention policy has been reviewed. | News and sentiment | Select a source with accessible fields and confirm terms/content availability; determine whether feed summaries suffice for classification. | **Resolved (2026-12-14):** Use SEC Press Releases RSS (`https://www.sec.gov/news/pressreleases.rss`, public domain, requester-identifying `User-Agent`, one bounded HTTP GET <= 2 MB, 10s timeout). Store RSS metadata and summary (`title` + `description`/summary) only—never scrape full HTML pages. Tag `related_coins` deterministically via keyword/ticker matching (`BTC`/`Bitcoin` -> `BTCUSDT`, `ETH`/`Ethereum` -> `ETHUSDT`; empty list if neither matches). Retain normalized items in PostgreSQL for the local demo lifecycle; CI uses disposable DBs and recorded fixtures. |
| Sentiment model license and packaged artifact | FinBERT is proposed, but exact model revision, package/model license obligations, attribution, footprint, and redistribution terms are unverified. | News and sentiment; release packaging | Confirm model and tokenizer revision, package/model licenses, redistribution and attribution requirements, and runtime footprint. | **Resolved (2026-12-14):** Pin `ProsusAI/finbert` to Hugging Face commit `4556d13015211d73dccd3fdd39d39232506f3e43` (Apache-2.0; `transformers` Apache-2.0; `torch` BSD-3-Clause) with attribution. Do not commit model weights to Git; cache the pinned revision locally for demo runs. CI (`CI / unit`, `CI / integration`) uses a deterministic fixed-output stub/replay `SentimentAnalyzer` implementing the same port. Score mapping `v1`: `label = argmax(POSITIVE, NEUTRAL, NEGATIVE)`, `confidence = max probability` in `[0, 1]`, `score = 0.0` if `NEUTRAL` else `P(POSITIVE) - P(NEGATIVE)` in `[-1, 1]`. |
| Azure deployment topology | Azure is named as a target platform, but no Azure service plan, networking, identity, secrets, or cost envelope is approved. Local Docker is the demo environment. | Deployment and operations | Confirm intended deployment audience/environment, available services, network exposure, identity/secrets, and operational constraints. | Approve an Azure deployment view and deployment ADR before writing cloud infrastructure or deployment configuration. |
| Search pause/resume details and experiment traceability | The original design mentioned a database flag but did not define acknowledgment or crash recovery boundaries. | Strategy search; leaderboard; realtime/dashboard UI | Preserve the task 3.9 boundary and run-input provenance; frontend inspection remains subject to the existing UI approval gate. | Resolved for backend task 3.9: an active candidate causes `pause_requested`; its valid lease owner (or a worker reclaiming its expired lease) commits the result before the run becomes `paused`. Queued candidate work remains durable and claimable after resume. Completed candidate index and stop-condition progress are stored in PostgreSQL. Before evaluation, reloaded candles must hash to the immutable run dataset hash; otherwise fail with `dataset_changed` without writing an experiment. Added scenarios to the strategy-search spec; no UI behavior is authorized here. |

## Approval boundaries

- **Resolved: search eligibility.** A candidate combines at least two strategies; a
  one-strategy eligible set is rejected. The search spec records the rejection scenario.
- **Resolved: ranking null eligibility.** A completed backtest with a null profit factor
  or Sharpe ratio remains a valid experiment but is excluded from the leaderboard.
  Null entries never enter either sort direction. The leaderboard spec records this rule.
- **Resolved for scheduler design: round-robin fairness.** Dispatch among job classes
  uses round-robin scheduling; an orchestrator waiting for candidate results does not
  hold a worker execution slot. Recovery and starvation tests must prove this before
  task 3.9 can be checked.

- **Resolved: missing volume contract.** Volume is nullable end-to-end. Historical and live
  candles preserve missing source volume as null; an aggregate's volume is null if any
  source candle in its interval has null volume. OHLC values remain required. The market
  data and dashboard scenarios define this behavior.

- The owner accepted force-closing an open position at the final candle close, applying exit
  costs, and counting it as closed on 2026-11-30. This is reflected in the backtesting
  spec, active design, and [ADR-006](adr/006-backtest-execution.md).
- Python/FastAPI, the two-role modular monolith, PostgreSQL queue, and the local demo
  topology remain the approved baseline. This register does not reopen those choices.
- UI v0.1 remains approved only for the recorded mockup. A material UI change requires
  explicit approval in [approvals.md](../design/approvals.md) before frontend work.
