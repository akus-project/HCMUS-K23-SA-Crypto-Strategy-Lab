# ADR-005: pretrained sentiment behind an analyzer port

Why collection and sentiment classification stay behind worker-side ports.

The news flow keeps provider input and model inference behind adapters.

![Proposed data flow news diagram](../../artifacts/archify/data/data-flow-news.png)

[Editable Archify source](../../artifacts/archify/data/data-flow-news.json) | [Interactive view](../../artifacts/archify/data/data-flow-news.html)

**Status:** collector and analyzer adapters implemented; accepted real local FinBERT packaging/readback and independent model capacity remain outstanding ([#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63), [V2 proposal](../refinement-proposal.md)).

**Decision:** The Python worker (`lab.worker`) runs a bounded periodic collector (`_news_collector_loop`, every 5 minutes) fetching CoinDesk (`https://www.coindesk.com/arc/outboundfeeds/rss/`), Cointelegraph (`https://cointelegraph.com/rss`), and SEC Press Releases (`https://www.sec.gov/news/pressreleases.rss`) via `RssNewsProvider` (metadata and summary only, bounded HTTP GET <= 2 MB, 10s timeout) with per-provider failure isolation. Sentiment classification runs behind the `SentimentAnalyzer` port outside the API event loop: `GeminiSentimentAnalyzer` (`gemini-3.5-flash-lite` via `httpx` when `GEMINI_API_KEY` is configured) or `FinBertSentimentAnalyzer` (`ProsusAI/finbert` pinned to Hugging Face commit `4556d13015211d73dccd3fdd39d39232506f3e43`, Apache-2.0). Score mapping `v1` sets `label = argmax(POSITIVE, NEUTRAL, NEGATIVE)`, `confidence = max probability` in `[0, 1]`, and `score = 0.0` if `NEUTRAL` else `P(POSITIVE) - P(NEGATIVE)` in `[-1, 1]`. Point-in-time snapshots include items iff `published_at > T - W`, `published_at <= T`, and `crawled_at <= T`, recording an immutable `input_hash` (SHA-256 of sorted `(news_id, model_version, score_mapping_version)` tuples). Failed items remain unclassified.

**Why and when:** Keeping collection and model inference behind `NewsProvider` and `SentimentAnalyzer` ports allows swapping between hosted API inference (`gemini-3.5-flash-lite`, zero local ML dependencies) and local weights (`ProsusAI/finbert`) without changing storage, API endpoints, or strategy behavior.

**Consequences:** `GEMINI_API_KEY` is loaded from environment/`backend/.env` and never committed; if absent, articles remain stored as unclassified and CI (`CI / unit`, `CI / integration`) continues to use deterministic `FixedSentimentAnalyzer` stubs. Source: [design](../../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md), [news spec](../../../openspec/specs/news-sentiment/spec.md), [decision gates](../decision-gates.md).
