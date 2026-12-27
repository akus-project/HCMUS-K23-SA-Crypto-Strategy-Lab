# Design

## Context

Reuse inventory — `backend/src/lab/news/rss.py` bounds SEC RSS input. `service.py` in that package provides `collect_once` and `classify_pending`. Reuse `persistence.py`, `analyzer.py`, `sentiment.py`, `backend/tests/integration/test_news_{collection,sentiment,api}.py` and `docs/architecture/adr/005-sentiment.md`. The metadata-only `backend/sec_news/ingest.py` has a different purpose.

## Goals / Non-Goals

Close the runtime evidence gap while preserving stored-only reads and isolation from technical jobs. Keep model packaging gated by the existing deferral. No scheduler, new model, public endpoint or strategy redesign.

## Decisions

Propose `backend/src/lab/news/run_once.py` as a separate one-shot worker entrypoint. Reuse the current provider, existing requester identity convention, one bounded fetch and a single pending batch of at most 100. Commit collection before inference. Keep network and model work outside long database transactions. Publish safe counts and failure categories, distinguish empty results from errors and allow subsequent runs to retry pending items. Keep `FixedSentimentAnalyzer` confined to deterministic tests. Do not invoke the model on browser reads because model latency would affect every reader.

Subject to explicit approval, package the existing lazy adapter's `torch` and `transformers` dependencies in an isolated worker build using `backend/pyproject.toml` and `backend/Dockerfile`, regenerating the lock through project tooling. Use the ADR-pinned revision and read-only local assets. Require approval of package versions, license, asset delivery and resource limits before packaging. Document the invocation in `docs/operations/local-runbook.md`. Reuse existing tests. No new schema, API or replacement of the normal worker.

Preserve `docs/design/mockups/crypto-strategy-lab-v0.2.html`, the Light/Dark tokens in `docs/design/coinbase-design.md` and `docs/design/approvals.md`. Material UI changes require a new approved mockup.

## Risks / Trade-offs

Absent assets → keep stored articles unclassified and fail visibly. Empty BTC window → present actual counts and a separately dated real article. Late crawls → test both timestamps against the current as-of specification.

## Migration Plan

Trial on an isolated database. Roll back by withdrawing the one-shot invocation and optional image. Preserve records and provenance. No changes to the main worker lifecycle.
