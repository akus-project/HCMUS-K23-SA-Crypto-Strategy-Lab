# Design

## Context and reuse inventory

`backend/src/lab/api.py`, `backend/src/lab/backtest/experiments.py`, `backend/src/lab/backtest/trace.py`, `backend/src/lab/search/queue.py`, `backend/src/lab/search/orchestration.py`, `backend/src/lab/leaderboard/persistence.py`, `migrations/versions/0004_experiments.py` through `0012_result_outbox_shadow.py`, `backend/tests/integration/test_search_api.py`, `test_trace_api.py` and `test_leaderboard.py` define today's ownerless graph. Use `v28-validate-research-identity` for the principal. The [graph inventory](../../../../docs/architecture/v2-8-security-plan.md) maps descendants and shared sources.

## Goals / Non-Goals

**Goals:** Owner-checked research graph, quarantined historical data, reproducible rollback with original hashes.

**Non-Goals:** Rank cutover/tickets (private-delivery change), job receipt/fairness (admission change), generic public sharing or ML ownership changes.

## Decisions

- Resolve principal once at API ingress; stamp it on definition, run, job, experiment and accepted outbox ancestry; nested trades/traces inherit through a verified parent join. Use owner predicate for detail, list, count, page, mutation and referenced strategy at the transaction boundary. Rejected: controller-only checks (TOCTOU and forgotten nested readers). Database role/RLS is a later defense-in-depth gate in service isolation, never a replacement for explicit owner queries.
- Additive backfill: count and hash before migration, attach a dedicated legacy principal to existing root and projection lineage, verify descendants/FKs, hashes and per-context parity; never fabricate `ResultCommitted.v1` or reassign on first login. Restricted operator attribution requires separate explicit authorization and an auditable whole-graph transaction. Rejected: deriving owner from email, browser IP or strategy name.
- Keep global candle/provider news datasets shared and read-only; quarantine any ambiguous research-linked snapshots until attribution is proven. Current score/tie/seed/version semantics stay fixed.
- Existing `/api/leaderboard` and `/api/leaderboard/shadow` rows, ranks and revision/error status are global to a market context. Deny OIDC research reads of both pending #102's owner-scoped projection; filtering rows after global ranking is not private. Do not change ranking, shadow-watermark semantics or `/ws` under #100.
- Run any legacy attribution only through a restricted offline operator action, never a researcher-facing claim route: require an identified actor, reason, target principal and complete exclusively attributable graph; reject shared or ambiguous ancestry and active work. Make ownership updates and append-only audit evidence one transaction; retain unchanged research payloads, hashes and historical events. A read-only rollback rehearsal on disposable data proves the original trusted-demo legacy lookup without dropping owner history.
- The operator-only `backend/src/lab/research_attribution.py` action accepts an existing `lab_migrator` connection, explicit legacy run UUID, target OIDC principal, actor and reason. It refuses active/mixed/shared graphs, locks the run and descendants, defers owner-ancestry FKs only inside its transaction, moves roots and pointers together, and records immutable counts and a digest in `research_attribution_audit`. `lab_app` receives no audit permission or definition-update permission. The migration trigger permits only `lab_migrator` to change a legacy definition's owner, never its immutable strategy, version or parameters; the audit row cannot be updated, deleted or truncated. A missing role, incomplete graph or any FK failure rolls back the whole transaction.
- Read-only rollback means retaining the additive owner schema and all audit/evidence while disabling OIDC research access; populated owner lineage cannot be Alembic-downgraded. The prior trusted-demo path is available only behind the existing verified loopback launcher. A destructive schema downgrade is permitted only on an empty disposable database and is not a recovery procedure.

## Approval record

Khoa separately approved (1) the #100 schema/API boundary and (2) restricted operator-only audited atomic whole-graph attribution at **16:27 ICT on 2026-12-29**. [Issue #100 approval record](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/100#issuecomment-8180954902). This authorizes synthetic-only implementation and disposable-data testing, not real attribution, live migration, public ingress, real credentials or work owned by #102. Required named exact-head checks and the newest post-ready run still gate completion and merge.

## New surface, removal and evidence

Future owner mapping tables/columns and FK/indexes, an Alembic migration, repository predicates and audited attribution path require separate schema/API approval. No new dependency is selected. Replace unrestricted research reads and anonymous writer paths only after identity is available; retain isolated legacy read and rollback. `Analyze Code / integration`, `unit`, `lint`, `build`, `docs` and hash/parity reports.

## Risks / Trade-offs

Partial graph backfill → block public reads, restore private/read-only mode, preserve owner metadata and immutable rows. Unauthorized operator claim → separate action/privilege plus audit log, not implicit admin browsing. Owner mismatch on worker retry → derive owner from persisted run in committed result transaction.

## Migration Plan

Backup/count/hash; additive nullable lineage and quarantined backfill; verify whole graph and write-path stamping, then enforce scoped constraints before public reads. Rehearse rollback routing without deleting owner/event history or old result lookup. Never flip rank cutover here.

## Disposable migration and rollback rehearsal

On 2026-12-29, a separate local `csl100rehearsal2` database owned by the disposable migration role was upgraded to `0012_result_outbox_shadow`, populated with synthetic research, then upgraded to `0013_research_ownership`. Twelve tables each retained one row and exactly the same canonical payload SHA-256: definitions, runs, jobs, experiments, trades, outbox, visible ranks, context revisions, trace jobs, trace artifacts, point pages and candle pages. All five owner-bearing roots became `legacy:quarantine`; neither deleting the run nor deleting its experiment could erase outbox evidence.

Representative unchanged digests: experiment `fccccdf395901ab8fbfe1aa2062701ff5e7d35c8242c42e9e2f9dcbecc5a531c`; trades `b19038013b46eb6b79c7d35305cd73113cf81cbfd8d4501a2623468ba9d4d416`; outbox `1896ecbc9c194a0e4cefef9140e2ca6de7a1f56c940da943e896200b48f42c7f`; trace points `98e529dc14ce4cf6ded1dc915b15ca9bbaf540d60153d564ae9ac74a69053180`.

`alembic -c /workspace/migrations/alembic.ini downgrade 0012_result_outbox_shadow` refused populated lineage; all twelve post-refusal counts/hashes matched the pre-upgrade snapshot. The rehearsal used a disposable database created with `docker exec csl100audit-db-1 createdb -U postgres -O lab_migrator csl100rehearsal2`, not a live database. The first rehearsal reached parity but its harness caught the wrong psycopg integrity-error subclass during deletion checks; its failed log and database were retained, and the second rehearsal completed. These are local evidence, not completed CI gates.

Automated regression coverage additionally checks refused populated downgrade without changed payloads/revision, synthetic legacy loopback reads, foreign/unknown REST equality, inactive whole-graph attribution, active-trace/shared-graph refusal, operator privilege, repeated claim, append-only audit and transactional rollback. Attribution records matching before/after hashes and per-table counts, without modifying historical result events or their provenance.

Recovery is an operator procedure, not a new application flag: stop the disposable workers, retain the owner-aware schema/runtime, select `LAB_AUTH_MODE=trusted-demo`, remove any deployed-mode setting, and start the existing loopback-only launcher with PostgreSQL `default_transaction_read_only=on` in the connection options. Do not reuse an OIDC/public listener or publish a port externally. The regression passes the encoded connection option `options=-c%20default_transaction_read_only%3Don` to real PostgreSQL: definition/run/experiment/trade reads succeed, definition creation returns a generic service-unavailable response, and no historical payload is rewritten. Returning to OIDC is a separate operator decision, not part of rollback.
