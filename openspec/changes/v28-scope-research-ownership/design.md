# Design

## Context and reuse inventory

`backend/src/lab/api.py`, `backend/src/lab/backtest/experiments.py`, `backend/src/lab/backtest/trace.py`, `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/leaderboard/persistence.py`, `migrations/versions/0004_experiments.py` through `0012_result_outbox_shadow.py`, `backend/tests/integration/test_search_api.py`, `test_trace_api.py` and `test_leaderboard.py` define today's ownerless graph. Use `v28-validate-research-identity` for the principal. The [graph inventory](../../../docs/architecture/v2-8-security-plan.md) maps descendants and shared sources.

## Goals / Non-Goals

**Goals:** Owner-checked research graph, quarantined historical data, reproducible rollback with original hashes.

**Non-Goals:** Rank cutover/tickets (private-delivery change), job receipt/fairness (admission change), generic public sharing or ML ownership changes.

## Decisions

- Resolve principal once at API ingress; stamp it on definition, run, job, experiment and accepted outbox ancestry; nested trades/traces inherit through a verified parent join. Use owner predicate for detail, list, count, page, mutation and referenced strategy at the transaction boundary. Rejected: controller-only checks (TOCTOU and forgotten nested readers). Database role/RLS is a later defense-in-depth gate in service isolation, never a replacement for explicit owner queries.
- Additive backfill: count and hash before migration, attach a dedicated legacy principal to existing root and projection lineage, verify descendants/FKs, hashes and per-context parity; never fabricate `ResultCommitted.v1` or reassign on first login. Restricted operator attribution requires separate explicit authorization and an auditable whole-graph transaction. Rejected: deriving owner from email, browser IP or strategy name.
- Keep global candle/provider news datasets shared and read-only; quarantine any ambiguous research-linked snapshots until attribution is proven. Current score/tie/seed/version semantics stay fixed.

## New surface, removal and evidence

Future owner mapping tables/columns and FK/indexes, an Alembic migration, repository predicates and audited attribution path require separate schema/API approval. No new dependency is selected. Replace unrestricted research reads and anonymous writer paths only after identity is available; retain isolated legacy read and rollback. `Analyze Code / integration`, `unit`, `lint`, `build`, `docs` and hash/parity reports.

## Risks / Trade-offs

Partial graph backfill → block public reads, restore private/read-only mode, preserve owner metadata and immutable rows. Unauthorized operator claim → separate action/privilege plus audit log, not implicit admin browsing. Owner mismatch on worker retry → derive owner from persisted run in committed result transaction.

## Migration Plan

Backup/count/hash; additive nullable lineage and quarantined backfill; verify whole graph and write-path stamping, then enforce scoped constraints before public reads. Rehearse rollback routing without deleting owner/event history or old result lookup. Never flip rank cutover here.
