# ADR-005: pretrained sentiment behind an analyzer port

Why pretrained sentiment stays behind a worker-side analyzer port; this is a design decision, not implemented behavior.

The news flow keeps provider input and model inference behind adapters.

![Proposed data flow news diagram](../../artifacts/archify/data/data-flow-news.png)

[Editable Archify source](../../artifacts/archify/data/data-flow-news.json) | [Interactive view](../../artifacts/archify/data/data-flow-news.html)

**Status:** selected in active OpenSpec design; unimplemented.

**Decision:** The Python worker fetches SEC Press Releases RSS (`https://www.sec.gov/news/pressreleases.rss`, metadata and summary only, one bounded HTTP GET <= 2 MB, 10s timeout) and runs `ProsusAI/finbert` pinned to Hugging Face commit `4556d13015211d73dccd3fdd39d39232506f3e43` (Apache-2.0) through a `SentimentAnalyzer` adapter outside the API event loop. Score mapping `v1` sets `label = argmax(POSITIVE, NEUTRAL, NEGATIVE)`, `confidence = max probability` in `[0, 1]`, and `score = 0.0` if `NEUTRAL` else `P(POSITIVE) - P(NEGATIVE)` in `[-1, 1]`. Point-in-time snapshots include items iff `published_at > T - W`, `published_at <= T`, and `crawled_at <= T`, recording an immutable `input_hash` (SHA-256 of sorted `(news_id, model_version, score_mapping_version)` tuples). Failed items remain unclassified.

**Why and when:** This supplies the course's collect/store/analyze pipeline without a project-specific training workflow. It stays an in-process worker module so the demo has no separate model service; the analyzer port keeps later replacement possible. Custom training adds dataset work; hosted inference adds demo-time network dependence.

**Consequences:** Model weights are not committed to Git; the pinned revision is cached locally for demo runs while CI (`CI / unit`, `CI / integration`) uses a deterministic fixed-output stub/replay `SentimentAnalyzer` implementing the same port. `ProsusAI/finbert` (Apache-2.0), `transformers` (Apache-2.0), and `torch` (BSD-3-Clause) attribution obligations apply. CPU throughput remains unmeasured until benchmarked. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [news spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md), [decision gates](../decision-gates.md).
