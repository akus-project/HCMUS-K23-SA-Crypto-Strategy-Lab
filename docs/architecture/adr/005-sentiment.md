# ADR-005: pretrained sentiment behind an analyzer port

Why pretrained sentiment stays behind a worker-side analyzer port; this is a design decision, not implemented behavior.

The news flow keeps provider input and model inference behind adapters.

![Proposed data flow news diagram](../../artifacts/archify/data/data-flow-news.png)

[Editable Archify source](../../artifacts/archify/data/data-flow-news.json) | [Interactive view](../../artifacts/archify/data/data-flow-news.html)

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** The Python worker fetches one configured RSS feed and runs a pinned `ProsusAI/finbert` model through a `SentimentAnalyzer` adapter, outside the API event loop. Confidence is separate from signed sentiment score; failed items remain unclassified.

**Why and when:** This supplies the course's collect/store/analyze pipeline without a project-specific training workflow. It stays an in-process worker module so the demo has no separate model service; the analyzer port keeps later replacement possible. Custom training adds dataset work; hosted inference adds demo-time network dependence.

**Consequences:** Model licensing, asset packaging, memory, CPU throughput and crypto-domain quality require review. Historical sentiment reproducibility is unresolved. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [news spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).
