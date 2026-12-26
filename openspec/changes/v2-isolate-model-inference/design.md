# Design

## Context

Reuse inventory: `backend/src/lab/news/ports.py`, news collection/store/analyzer modules under `backend/src/lab/news/`, `backend/src/lab/search/queue.py`, `backend/src/lab/worker.py`, `backend/src/lab/worker_health.py`, `backend/tests/unit/test_news_sentiment.py`, `backend/tests/integration/test_news_sentiment.py`, `test_news_collection.py`. #63 owns actual local-model assets and version pins.

## Goals / Non-Goals

Independent model restarts/concurrency and retryable versioned output, not another inference implementation. Keep news provider failure separate from model failure and technical compute.

## Decisions

- Use PostgreSQL leased classification jobs with a bounded batch and worker memory/concurrency limit; reuse the existing idempotent `(news_id,model_version,mapping_version)` result identity. Reject an external HTTP ML service and Redis queue: either adds an unnecessary authority/failure path.
- Collection persists articles before classification; a model worker claims pending work, retries after lease expiry and writes one immutable versioned classification. No score means unclassified, never an invented neutral result for strategy use.
- Exercise one/two isolated process roles and kill/restart alongside technical backtest and four chart contexts; report observed backlog/health, not estimated capacity.

## New surface and removal

Proposed new files: isolated model-worker entrypoint and process/fault fixtures; approved deployment wiring if needed. New dependencies/model assets: none beyond #63's separately approved pins; no new public HTTP API, additive model backlog/health diagnostics only if approved. Replace in-process model job consumption after parity; keep storage/news reads unchanged. No UI work.

## Risks / Trade-offs

Model asset unavailable → keep stored article unclassified and health unavailable; technical results unaffected. Reclaimed lease races → generation fence plus unique versioned result. Process memory pressure → enforce resource cap, record peak RSS/cold start on the approved host.

## Migration Plan

First verify #63 real-model packaging/readback. Start one separate worker against a disposable backlog, compare one/two workers, then disable old classification consumption; rollback to previous worker role without erasing stored articles or historical predictions. Schema/deployment approval precedes implementation.
