# Design

## Context and reuse inventory

`backend/src/lab/api.py` submits runs; `backend/src/lab/search/queue.py` durably leases work; `backend/src/lab/search/orchestration.py` performs preflight/candidate creation; `backend/src/lab/search/bounds.py` implements current global limits. `backend/tests/integration/test_search_queue.py`, `test_search_api.py` and `backend/tests/unit/test_api.py` provide deterministic fixtures. Requires owner stamping from `v28-scope-research-ownership`.

## Goals / Non-Goals

**Goals:** Atomic owner-key receipt and accepted run; bounded per-owner and global work with no starvation.

**Non-Goals:** Change result ordering, acceptance fence, replay hashes, Redis authority, rank/WS routing.

## Decisions

- A durable receipt keyed `(owner,command,key)` stores canonical request digest and accepted run/status in the same PostgreSQL transaction as the queue acceptance. Conflict on differing digest; concurrent exact retries return the existing accepted record. Rejected: in-memory/Redis-only deduplication, which loses acceptance on restart/eviction.
- Admission checks owner activity, outstanding candidates, global work and bounded queue atomically before expensive history/evaluation. Preserve #78's four outstanding candidates/run and eight globally active evaluations; ADR-010's 2 active runs, 1,000 candidates, 6 submits/minute and 60 history reads/minute are **illustrative only**, not authorized values. A measured decision must specify actual quotas, key size/entropy, receipt TTL, expiry response, fairness bound and `Retry-After` before implementation; no default guessed by this plan.
- Enforce a bounded fair dispatch across ready owners without modifying `(run_id,index)` result acceptance order; an admitted job is never discarded to enforce a later quota. Rejected: one shared FIFO with only request rate limits (can starve another tenant).

## New surface, removal and evidence

Future receipt/admission schema, search route key contract and owner-aware queue queries require approval; no new dependency. Replace unbounded per-owner acceptance, not global stop conditions or committed results. `Analyze Code / integration`, `unit`, `lint`, `build` plus before/after-commit fault injection and noisy-owner trials.

## Risks / Trade-offs

Quota contention → bounded 429/503 response without phantom acceptance. Receipt retention → explicit expired-key response and preserved historical run identity. Fairness overhead → measure queue age and adjust only after owner-approved budgets.

## Migration Plan

Enable only for attributed owners after owner schema; migrate no historical receipts, and retain accepted old runs without synthesizing keys. Roll back admission routing to private/read-only service if receipt invariants fail; do not delete accepted work.
