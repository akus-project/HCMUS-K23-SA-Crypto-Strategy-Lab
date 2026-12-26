# Design

## Context

Reuse inventory: `backend/src/lab/search/orchestration.py`, `queue.py`, `service.py`, `backend/src/lab/backtest/experiments.py`, `backend/tests/unit/test_search_orchestration.py`, `backend/tests/integration/test_search_queue.py`, `test_search_service.py`. ADR-008 describes the present single-index owner and proposed watermarks.

## Goals / Non-Goals

Bound concurrency while keeping reproducible stop winners and existing ranking inputs. This stage does not change candidate scoring or move commands to Redis.

## Decisions

- Reserve up to W=4 outstanding indices per run in the illustrative trial and no more than G=8 actively evaluating system-wide; make limits bounded runtime defaults only with separately approved config/schema. Distinguish reservations from actual evaluations and preserve round-robin class fairness. Reject unconstrained queue filling: it breaks resource and stop budgets.
- Stage outcomes (including terminal failure) by index. Advance a contiguous acceptance watermark under a fenced coordinator; only accepted indices change tested/best/no-improvement and produce downstream results. Higher speculative work at ordered stop is discarded. Reject completion-order commits: they change the stop winner.
- Pause stops refill and drains valid admitted work in index order or fences retryable slots; never report paused while an old owner can commit. Persist active-time cutoff; an unfinished candidate at the duration boundary creates no experiment. The old serial run path remains available for rollback.

## New surface and removal

Proposed new persisted fields: reservation/acceptance watermarks, outcome staging, per-run limits and fencing generation; additive run progress counters. New files: focused parallel reservation/outcome tests; reuse existing queue/orchestrator modules. New dependencies: none. Public API: additive progress counters only; no new browser control. Replace single-index reservation for *new* parallel runs after parity; retain legacy serial reads. Migration requires explicit approval.

## Risks / Trade-offs

Up to W-1 speculative evaluations discarded at stop → count separately, never rank. Runtime duration cannot replay scheduler timing → persist observed cutoff and replay accepted results, not wall-clock ordering. Database contention → benchmark W=1 and W=4 on identical frozen work and fall back to serial if not justified.

## Migration Plan

Add compatible staging/watermark storage, exercise two-run crash/lease races, then enable parallel admissions for new runs only. Drain/fence in-flight work before rollback; retain accepted experiments and resume old-version serial runs through their previous path.
