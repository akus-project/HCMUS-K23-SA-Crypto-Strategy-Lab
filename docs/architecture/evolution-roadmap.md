# Evolutionary architecture roadmap

**Status:** proposed evolution scenarios for review. This page does not change the
approved MVP architecture or authorize implementation of later stages.

## Read this roadmap

The [architecture overview](README.md), active [OpenSpec design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), and [ADRs](adr/README.md) remain the source of truth for the MVP. This roadmap adds decision gates for possible later transitions; it is not a replacement design or a delivery commitment.

Three evidence classes are kept separate:

- **Implemented:** At the `main` snapshot reviewed on 2026-12-01 (`6f29c3f`), the repository has the application scaffold, PostgreSQL/Alembic foundation, local Compose setup, and CI. The strategy engine is in open PR #15; operational logging and health work is in open PR #16. Those PRs are not represented as merged behavior here. Search jobs, market ingestion, sentiment, and the dashboard's business flows are not complete in this snapshot.
- **Approved MVP design:** one Python package with separate API and worker roles, PostgreSQL as the durable store and job queue, one API-owned market ingester, one API WebSocket hub, bounded workers and client buffers, and no Redis or external broker. Azure deployment topology and performance capacity remain undecided or unmeasured. See [ADR-001](adr/001-python-two-roles.md), [ADR-002](adr/002-postgres-queue.md), [ADR-007](adr/007-websocket-backpressure.md), and the [deployment view](deployment-view.md).
- **Proposed / hypothetical:** all V2–V4 topologies, quantities, triggers, and verification targets below. They are planning envelopes, not measured capacity, approved product scope, or SLOs.

The workload ladder adapts the user-provided course evolution exercise for architecture analysis. That exercise's larger stages include accounts, VIP analysis, news volume, and up to 50 currency pairs; those are not requirements of this repository's single-researcher MVP. Its figures are retained as hypothetical load-test profiles so the stages are comparable. Do not infer a cloud bill from the relative cost notes; no Azure service or price plan is approved.

## Workload envelopes

The source model assumes 30 REST requests per DAU per day, one request per active user per 10 seconds at peak, 70% chart/news reads, and 80% of concurrent users holding one WebSocket that receives one 300-byte update per second. Average RPS is `DAU × 30 / 86,400`; peak RPS is `concurrent users / 10`. Payload, TLS, reconnect bursts, indexes, WAL, replicas, and backups add load beyond the simple storage estimates.

| Stage | DAU / concurrent | Market / content envelope | REST envelope | WebSocket envelope | Status |
|---|---:|---|---:|---:|---|
| V1 pilot | 100 / 10 | 1 pair, 2 feeds, 200 articles/day | 0.035 average / 1 peak RPS | Approved MVP uses one browser WebSocket; capacity unmeasured | Course scenario; MVP capacity unmeasured |
| V2 growth | 10,000 / 1,000 | 5 pairs, 10 feeds, 2,000 articles/day (assumed) | 3.47 average / 100 peak RPS | Use the approved WebSocket contract; no target for this profile | Hypothetical test profile |
| V3 distributed | 100,000 / 10,000 | 20 pairs, 30 feeds, 10,000 articles/day | 34.7 average / 1,000 peak RPS | 8,000 connections and 2.4 MB/s at the 80% assumption | Hypothetical test profile |
| V4 high availability | 1,000,000 / 100,000 | 50 pairs, 50 feeds, 50,000 articles/day | 347 average / 10,000 peak RPS | 80,000 connections and 24 MB/s at the 80% assumption; 100,000 and 30 MB/s if all concurrent users connect | Hypothetical test profile |

V4's exercise estimates add 72,000 one-minute candles/day (about 7.2 MB raw at 100 bytes/candle), 5 GB/day of raw article HTML and 250 MB/day of normalized content, before indexes, WAL, replicas, and retention. It also estimates up to 700 MB/s of uncached chart snapshots at peak under its 100 KB snapshot assumption. This makes cache-miss fan-out, content retention, and network egress more material than closed-candle storage. AI job estimates (about 11,000/day at V3 and 60,000/day at V4) depend on VIP adoption and an external provider; they are not an MVP requirement or a throughput claim.

The course exercise uses periodic REST polling in its V1/V2 example. This repository's approved MVP design uses a browser WebSocket, so the roadmap retains that contract and does not treat polling-to-WebSocket as a required transition.

### Strategy Lab compute profile — hypothetical

The separate Crypto Strategy Lab Architecture Fit exercise proposes **100,000 backtests per day**. Treat this as a stress profile, not MVP scope, a measured capacity, or an approved SLO. Daily volume alone does not specify the arrival pattern, dataset size, strategy cost, or completion deadline; benchmark both a steady arrival rate (about 1.16 runs/second averaged across a day) and burstier search submissions before estimating capacity.

Measure candidate throughput and CPU time by strategy, historical-candle reads and cache effectiveness, database I/O, queue depth and oldest-job age, admission/rejection behavior, and completion latency. Exercise fairness between interactive backtests and search batches; worker termination and retry after execution but before acknowledgment; duplicate delivery; and idempotent result persistence. Start with bounded PostgreSQL-backed work and safe worker concurrency. Consider a separate compute pool, read model, or durable broker only when these measurements identify a bottleneck that query/data-access tuning and bounded worker scaling do not resolve. Keep accepted-job recovery and experiment provenance intact through any transition.

## V1 — Current MVP: bounded modular monolith

**Workload assumption:** use the pilot profile only as a starting test case: up to 10 concurrent researchers, 1 peak REST RPS, the approved BTCUSDT/ETHUSDT scope, four independent charts, and bounded background work. The exercise's 100 DAU and news figures are illustrative; the approved product remains a single-researcher dashboard. No production capacity has been established.

**Architecture and bottlenecks:** retain the approved API and worker roles, PostgreSQL store/queue, single ingester, and in-process WebSocket hub. Likely pressure points to measure are CPU and memory contention from backtests/model inference, PostgreSQL query and queue contention, disk growth if raw content is retained in PostgreSQL, and slow-client buffers. The current scaffold and open PRs do not yet provide workload measurements.

**Alternatives and trade-offs:** first tune queries, indexes, worker bounds, batch sizes, retention, and vertical resources. This keeps operations and failure modes limited. Premature Redis, a broker, microservices, or multiple market collectors add network and recovery paths without evidence.

**Verification baseline:** once the relevant capabilities exist, replay representative chart reads, a bounded search, a worker restart, a market disconnect/backfill, and a slow WebSocket client. Capture CPU, memory, request p50/p95/p99, database query/lock time, queue age, disk growth, and event-to-client freshness. These measurements establish the baseline; the present architecture docs make no claims about their values.

## V1 → V2 — Performance optimization and resource separation

**Workload assumption:** test the V2 envelope (100 peak REST RPS and 1,000 concurrent users) and keep per-capability workload separate. The course exercise proposes 10,000 DAU, five pairs, ten news feeds, and 2,000 articles/day; its V2 content count is an assumption, not a project requirement.

**Trigger and bottlenecks:** investigate this transition if a representative run shows API CPU above 85%, chart p95 near or above 1.5 seconds, PostgreSQL disk growth dominated by raw HTML, missed content due to crawler failures, or foreground latency caused by worker CPU/I/O. These are course exercise symptoms to reproduce, not current observations.

**Proposed changes:** separate API, PostgreSQL, and bounded background compute onto independently sized resources; persist job leases/retries and source watermarks; move raw article bodies to object storage if the product actually retains them; add a reverse proxy for TLS termination, compression, static assets, and routing when the deployment requires those functions. Keep PostgreSQL authoritative. Apply query limits, indexes, retention, and query-plan-driven partitioning before adding a cache.

**Redis gate:** a proposed trigger is that repeated hot reads account for at least 30% of PostgreSQL read I/O and, after query/index tuning, chart p95 still exceeds 800 ms at 100 peak RPS. Pilot Redis only if a warm-cache run cuts those reads by at least half and meets the latency target without violating the freshness bound; retain cold-cache and Redis-outage tests. Use bounded cache-aside entries keyed by normalized query and data version, short TTLs for changing candles, longer TTLs for closed data, single-flight and jitter. Cache failure must fall back to rate-limited database reads; durable state, job ownership, authorization, and experiment inputs stay in PostgreSQL. Compare Redis with PostgreSQL materialized/read models or in-process caching before approval.

**Benefits, cost, and risk:** resource isolation can reduce interference and object storage can slow database volume growth. Separate hosts/services, networking, backups, cache invalidation, stale reads, and Redis operations add cost and failure modes. A cache stampede or unbounded cache fallback can worsen a database incident.

**Decision test:** compare before/after under 100 peak RPS with the same query mix. The course exercise's proposed acceptance envelope is API CPU below 70%, chart p95 below 800 ms, job recovery after worker termination without lost accepted jobs, and slower database disk growth after raw-content separation. Record cache hit/miss latency, database reads/CPU, stale response age, and cold-cache results. If optimization meets the envelope without Redis, defer Redis.

**Migration and affected components:** deploy the reverse proxy and external resource endpoints alongside existing roles; move raw objects with checksums and verify reads before switching new writes; drain or lease-expire jobs rather than dropping them; warm cache gradually and preserve a database-only rollback. Affected areas: deployment, config/secrets, API read paths, content storage, job worker, backups, and [storage](storage-view.md). Azure-specific services require a separate deployment decision.

## V2 → V3 — Distributed processing and independent fan-out

**Workload assumption:** test 1,000 peak REST RPS, 10,000 concurrent users, 8,000 WebSocket connections at the stated 80% assumption (with 10,000 as the all-users stress case), 20 pairs, and 30 feeds. The course profile proposes p95 REST below 500 ms and AI completion within 60 seconds; both are proposed test targets, not measured or approved SLOs.

**Trigger and bottlenecks:** move beyond V2 after profiling shows that API CPU remains above 70% at the target load after optimization, WebSocket connections/fan-out consume enough event-loop or memory capacity to degrade REST p95, PostgreSQL queue contention or queue age misses job deadlines at the maximum safe worker count, or one workload class starves another. Scale the saturated resource only; do not infer a need for microservices from DAU alone.

**Horizontal scaling:** add stateless API replicas behind a health-checked load balancer when measured REST demand exceeds one instance's tested envelope. At the V3 profile, a proposed trigger is API CPU above 70% for 15 minutes or p95 above 500 ms at 1,000 peak RPS and 10,000 concurrent users after query/cache tuning, while database capacity has headroom. The separate V2 optimization gate remains CPU below 70% and chart p95 below 800 ms at 100 RPS. Scale workers independently when oldest-job age exceeds the approved queue-age budget for 15 minutes, keeping per-worker process/model limits. Add leader election or fencing before replicating the market ingester so only one active collector writes a given stream. Preserve idempotent writes and reconnect/backfill behavior. Horizontal scaling adds replica coordination, deployment, and database connection pressure.

**Independent WebSocket gateways:** split gateways from REST when connection count, outbound bytes, fan-out CPU, or event-loop lag causes REST or ingestion SLO failure, and the target can be reproduced with load testing. Use 8,000 concurrent WebSockets as the V3 profile (80% of 10,000 users); treat 10,000 sockets as a separate all-users stress case. A proposed trigger is that this load pushes REST p95 above 500 ms or event-to-client delay above 2 seconds, while an isolated gateway restores both targets and holds bounded memory through reconnect bursts. Gateways need shared subscription routing and a cross-instance update channel; each serves only subscribed topics, bounds slow-client buffers, and resynchronizes clients from a versioned REST snapshot after dropped or missed deltas. Keep one shared exchange collector; browsers and gateway replicas do not open a separate exchange feed per client.

**Broker gate and alternatives:** first scale the approved PostgreSQL queue and workers, then measure whether queue polling/claims, write contention, multi-consumer fan-out, or replay requirements are the limiting factor. A proposed trigger is oldest ready-job age above 15 seconds for interactive AI work or above its separately approved batch deadline for 15 minutes at target load, despite safe worker scaling; the 15-second value follows the course exercise's proposed AI queue budget and applies only if that feature is approved. A dedicated durable broker is justified when PostgreSQL still misses that measured queue-age/recovery target, or independent consumers need retention, replay, partitioning, and back-pressure. Use a transactional outbox, at-least-once delivery, idempotent consumers, bounded retries, and a dead-letter/re-drive procedure. Keep PostgreSQL the system of record. Redis Pub/Sub can carry ephemeral gateway updates but cannot replace the durable job queue or recover missed messages; a durable stream/broker is a separate decision. Compare managed queue, RabbitMQ, Kafka-compatible streaming, and continued PostgreSQL leasing against ordering, throughput, replay, operations, and cost needs before selecting one.

**Benefits, cost, and risk:** independent scaling and queue isolation improve resource use and failure containment. Load balancers, gateways, broker, read replicas, outbox relay, deduplication, eventual-consistency windows, network failures, and on-call operations increase complexity. Broker delivery can duplicate work; external AI calls may still repeat after a crash unless the provider supports idempotency.

**Decision test:** load-test a hot chart key and cold-cache reads at 1,000 REST RPS with 8,000 WebSockets; repeat with 10,000 sockets as the all-users stress case. Inject reconnect bursts, a slow client, cache outage, worker death between commit and acknowledgment, duplicate events, AI-provider delay, and one noisy news source. Verify REST p95 target, event-to-display freshness, bounded memory, queue age/deadlines, zero duplicate persisted results, fairness, replay/resynchronization, and graceful refusal when capacity is exhausted. Record replica lag and provider cost as well as latency.

**Migration and affected components:** externalize transient session/subscription routing; deploy gateways beside the existing hub; introduce versioned snapshot/delta contracts before clients switch; add outbox and idempotency records before moving consumers; drain PostgreSQL jobs into the new broker with dual-read/controlled cutover and replay reconciliation. Roll back by pausing new broker publishing and completing/draining in-flight jobs. Affected areas: API, WebSocket hub, market collector, notification path, worker scheduler/queue, PostgreSQL, frontend reconnect logic, load balancer, and observability.

## V3 → V4 — High availability across availability zones

**Workload assumption:** exercise 10,000 peak REST RPS, 100,000 concurrent users, up to 80,000 WebSockets at the 80% assumption (or 100,000 if all connect), 50 pairs, and 50 feeds. The course exercise proposes 1 million DAU, 99.9% availability, chart p95 below 500 ms, market freshness within 2 seconds, and AI completion within 60 seconds. Approve service objectives and measurement windows before treating these as commitments.

**Trigger and bottlenecks:** deploy multi-AZ only when an approved availability objective requires surviving an instance or AZ failure, measured traffic justifies reserved failover capacity, and failover exercises show the current single-zone recovery does not meet the objective. Multi-AZ is not a response to high throughput by itself; use horizontal scaling and per-component capacity evidence for that. A two-AZ application may serve traffic during a zone loss, while quorum-based stateful services often need three failure domains or a managed equivalent.

**Proposed changes:** spread load-balanced API, WebSocket, and worker replicas across zones; use health-based routing and autoscaling based on CPU/RPS/latency, active connections/network/event-loop lag, and queue age; adopt an HA PostgreSQL topology, broker quorum/replication where a broker was justified, replicated cache where cache availability is required, object-storage durability, cross-zone backups, and tested DNS/secrets/network failover. Keep region-level disaster recovery a distinct later decision; multi-AZ does not protect against regional or control-plane failure.

**Benefits, cost, and risk:** a zone failure can be absorbed without waiting for full service restore. Idle failover capacity, synchronous replication latency, cross-zone traffic, duplicate storage, quorum behavior, failover complexity, and 24/7 operations increase cost. Shared configuration errors, provider outages, region loss, and quorum loss remain possible.

**Decision test:** sustain 10,000 REST RPS and the 100,000-connection profile with both warm-cache and cold-cache traffic; run long enough to expose memory and connection churn. Remove an API instance, a worker, cache, broker leader (if present), and one AZ; force PostgreSQL failover; trigger mass reconnects; restore a backup. Measure availability over an agreed window, REST p95, market event freshness, accepted-job completion, data loss, queue recovery, and recovery times. The exercise's proposed thresholds are 99.9% availability, p95 below 500 ms, freshness within 2 seconds, RTO at most 5 minutes, and RPO 0 for synchronously acknowledged account/VIP writes during one-AZ loss. Cross-region proposals of RTO 4 hours/RPO 15 minutes require separate approval and drills.

**Migration and affected components:** provision the second/third-zone topology in parallel, replicate and verify data, rehearse role/fencing and database failover, then shift a small traffic share before full cutover. Keep a tested single-zone rollback only while data replication is compatible. Affected areas: all deployment and network boundaries, health/readiness checks, load balancers, PostgreSQL, queue/broker and cache, market-ingester leadership, backup/restore, secrets, alerts, runbooks, and incident ownership.

## Decision gates at a glance

| Change | Justified when evidence shows | Must remain true |
|---|---|---|
| Redis cache | After query/index tuning, hot reads are at least 30% of PostgreSQL read I/O and chart p95 exceeds 800 ms at 100 RPS; a pilot cuts those reads by at least half and meets p95 | PostgreSQL remains authoritative; fallback is bounded; freshness is visible and tested |
| Dedicated durable broker | At target load, oldest ready-job age exceeds 15 seconds for interactive AI (if approved) or the approved batch budget for 15 minutes despite safe worker scaling, or replay/isolation needs are unserved | Outbox, idempotency, bounded retries, DLQ/re-drive, and failure drills exist |
| Independent WebSocket gateways | At the V3 profile (8,000 sockets) or all-users stress case (10,000), REST p95 exceeds 500 ms or event delay exceeds 2 seconds; split test restores both targets | Shared collector, bounded buffers, versioned resync, and reconnect tests remain |
| Horizontal replicas | At 1,000 RPS and 10,000 concurrent users, API CPU exceeds 70% for 15 minutes or p95 exceeds 500 ms after tuning, with database headroom | Stateless routing, health checks, bounded resources, and singleton collector fencing are proven |
| Multi-AZ | An approved availability objective requires zone-failure tolerance and drills prove single-zone recovery misses it | Capacity, quorum, data-loss objectives, backups, failover and rollback are tested |

Every trigger is a proposal for an evidence review, not an automatic deployment action. Update the relevant [ADR](adr/README.md), [quality scenarios](quality-attributes.md), [deployment view](deployment-view.md), OpenSpec design, and product scope before approving a stage. The project brief and course exercise should not be conflated: future accounts, entitlements, expanded feeds/symbols, or new API behavior need their own approved requirements.

**Source basis:** active OpenSpec design and capability specs; ADR-001, ADR-002, ADR-004, and ADR-007; repository course brief; and the user-provided course architecture evolution exercise (workstation source, not tracked in this repository). The exercise's unmeasured assumptions and proposed targets are identified above as hypothetical.
