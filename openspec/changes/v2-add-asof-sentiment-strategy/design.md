# Design

## Context

Reuse inventory: `backend/src/lab/news/ports.py`, news snapshot/store modules under `backend/src/lab/news/`, `backend/src/lab/strategy/registry.py`, `backend/src/lab/backtest/experiments.py`, `backend/tests/unit/test_sentiment_strategy.py`, `test_news_sentiment.py`, `backend/tests/integration/test_news_sentiment.py`. Existing news spec already names a sentiment strategy and point-in-time provenance; see ADR-008 for missing availability and identity rules.

## Goals / Non-Goals

Optional, immutable historical sentiment input with explicit missing-input semantics. No classifier retraining, reclassification of old decisions or unbounded sentiment search.

## Decisions

- Resolve snapshot at each decision time T from first-seen/published `T-W < published_at <= T` and `crawled_at <= T`, using only classifications actually available by T for the pinned model/mapping. Freeze snapshot hash, versions and selected inputs into the accepted experiment. Reject reconstructing history from classifications created later: it leaks future knowledge.
- For absent/unclassified historical input, sentiment strategy yields HOLD with an explicit unavailable input state, not a fabricated NEUTRAL classification. Preserve existing generic empty-news neutral *display* snapshot contract; do not use it as proof of historical classification. Technical-only search does not depend on model availability.
- Threshold comparisons reuse the existing strategy contract and composite policies. Eligibility and resource budget must be explicitly approved before sentiment-dependent search admission; do not silently add it to every generator.

## New surface and removal

Proposed new files: focused as-of snapshot/strategy fixtures and the smallest strategy-input adapter; reuse existing strategy registry and news storage. New dependencies: none beyond #63's separately approved model. Public API/schema: additive declared sentiment-input and experiment snapshot identity, approval-gated. No deletion of existing display snapshot or technical strategies.

## Risks / Trade-offs

Historical classification availability may not be persisted for old records → mark them ineligible for new historical sentiment simulations, not backfill an invented availability time. Model outage → HOLD for explicit missing input and keep technical search available. Float engine → compare within existing numeric regime, do not change rank scoring.

## Migration Plan

Enable optional strategy only after real-model evidence and stored availability timestamps pass golden tests. Legacy experiments and technical-only runs remain unchanged. Roll back new admissions while preserving existing sentiment-linked experiments and lineage; approval required for any data/API migration.
