# Architecture refinement: scenario proofs and staged delivery

**Status:** proposed *unexecuted* acceptance for later stages, alongside specific shipped V2.1–V2.3 evidence below; the complete target is not deployed. [Proposal](refinement-proposal.md), [ADR-008](adr/008-substitution-and-replay-proposal.md) and [ADR-009](adr/009-durable-events-proposal.md) define earlier research-compute scope. [#64](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64) owns existing-engine goldens, substitution fixtures, PostgreSQL restart/gap tests, one/three-worker baseline, API interference and defense rehearsal; its task 3.2 remains **unchecked despite the issue being closed**, so do not claim independent final rehearsal. [#63](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/63) owns real collected-item inference and pinned model packaging; PR #75 remains separate. [V2.8 security](security-v2-8.md) is an additional design-only gate, not passed by a previous stage.

## Reproducible demonstration envelope (proposed trial, not capacity/SLO)

Use a fixed seed, two pinned datasets (BTCUSDT and ETHUSDT 1m final candles, 24h and 30d ranges), recorded feed/model fixtures plus **separately labeled real inference**, same Docker/Ubuntu host and PostgreSQL state, three warmed trials per variant, published commit/image and exact setup commands. Record dataset size/hash, per-strategy cost, 1 vs 3 worker processes, one vs two concurrent runs, `W=1` vs `W=4` admitted/run, global `G=8`, and one vs two isolated model processes with a memory limit. Trial A: **100 actual candidate evaluations**, one run. B: **1,000 actual evaluations**, two 500-candidate runs admitted together, with another interactive backtest and four chart contexts. C: burst 2×100 submissions while model inference handles 50 stored articles, one feed timeout and a projector restart. Separately drive 100 and 1,000 context-scoped leaderboard reads/s with warm and cold reads; optionally probe 5,000/s as an **aspirational stress profile**, not a requirement. A synthetic generator-only 10,000-candidate test is **not** backtest throughput.

For every trial report admitted/attempted/accepted/failed/discarded/in-flight counts, unique experiments and source/projected revisions; p50/p95/max result commit and rank-visible latency, queue oldest-ready and outbox oldest-unpublished/unprojected age, API p95 and event-loop lag, final-candle close→client delivery, CPU/RSS per process and PostgreSQL waits/locks/connections/WAL plus Redis memory/pending/stream trim. Benchmark a PG-only polled projector against PG+Redis on identical workload to show whether the broker's recoverable replay/consumer isolation is worth operating it. No result may claim 100,000 evaluated backtests/day based on 1,000 samples: estimate steady 100,000/86,400 ≈ 1.16/s *only with measured per-strategy cost and burst arrival assumptions*, state confidence and feasibility gap, and independently run a longer soak if capacity is claimed. Stop the run cleanly on resource budget exhaustion rather than silently rejecting accepted jobs.

**Proposed demonstration acceptance budgets, not measured service promises:** all accepted result identities reconcile (zero missing or double-counted), exactly one rank row per eligible result/context with existing score/tie/null rules, no more than four *outstanding* candidates/run or eight active evaluations system-wide, no client receives fresh status for unprojected rank; projector rank-visible lag p95 ≤ 10 s during B and catch-up ≤ 60 s after a ≤ 30 s projector outage in C **on the recorded host**. If these bounds fail, report bottleneck and trade-off; they are falsifiable design targets, not guarantees of any larger-scale throughput. Existing normal-operation final-candle delivery bound remains 5 s; include clock-offset estimates and count every missed final key after reconnect. Measure repeatability and report uncached recovery duration. A 100,000/day or 5,000-read/s claim needs its own sustained run and acceptance budget, not a chart of projected numbers.

## Seven quality drivers, eight lecturer questions

| Driver (§32) / §40 question | Given / When / Then acceptance scenario for a future approved issue | Evidence to retain; failure is meaningful |
| --- | --- | --- |
| **Modifiability, maintainability** / 1 MACD | Given known OHLC fixtures and a frozen MACD definition, when the strategy/indicator is registered and run through API → composite search → replay → leaderboard, then expected prefix signals/trades/rank match independent calculations and **no** changes are needed to engine/evaluator/ranker; an unknown indicator fails before commit. | Changed-file list, test showing fail-before/pass-after, Import Linter forbidden-edge fixture and CI `Analyze Code / unit`, `lint`, `integration`; trace overlay is separately labeled and needs UI approval. #64's existing registered test strategy is the prerequisite, not the same proof. |
| **Modifiability, maintainability** / 2 generator | Given two pinned generator IDs/versions and a common candidate, when run B crashes at reservation and result boundaries and resumes, then each `(run_id,index)` is admitted/accepted at most once, stored cursor/seed/eligible versions remain fixed and common candidate trades/metrics match; order of worker finishes cannot change stop winner. | Ordered candidate/result ledger, two-seed tests, repeated runs with shuffled finish order, rejection of missing algorithm/cursor; `Analyze Code / unit`, `integration`, `lint`. Extends #64's service-level substitution and existing durable-orchestration fixture, not a duplicate. |
| **Modifiability** / 3 provider | Given a second **recorded-format** market payload with UTC/unit, missing volume, open→final and duplicate revisions, when normalized, then final key set/hash/backtest/API chart payload match the canonical fixture without core or browser edits; invalid timestamp/finality is rejected. | Source attribution, changed-file diff and `Analyze Code / unit`, `integration`, `web`; #64 already covers recorded substitution. No live second exchange is asserted. |
| **Scalability, performance** / 4 100,000 backtests | Given A/B/C with same frozen dataset and three-worker comparison, when one slow candidate, two simultaneous searches, interactive backtest and 50 model items overlap, then admission stays bounded, neither run nor live charts starves, ordered counters reconcile and per-resource saturation is reported. | Three raw trials, parity W=1/W=4, latency distribution, accepted counts and numerical gap to 100,000/day; `Analyze Code / integration`, `build`, `web`, `docs`. **No** automatic extrapolated pass. |
| **Reliability** / 5 news outage | Given feed timeout and model process kill during C, when classification leases expire/retry, then stored article stays unclassified or versioned, backtest and four final-candle charts continue, and model backlog/health is visible; no neutral substitute is fabricated. | Correlated article/job/experiment timestamps and before/after counts; `Analyze Code / integration`, `web`. #63 owns first real model/readback; later independent capacity is a new issue. |
| **Reliability, modifiability** / 6 model swap | Given one approved real inference version and deterministic alternate adapter on same items, when model worker versions change and then restart, then `(news_id,model_version,mapping_version)` remains immutable, old snapshot hash and as-of replay stay fixed and new score has a distinct identity. | Model asset/license, cold-start/RSS, snapshot-hash differences, `T-W < published_at <= T` and `crawled_at <= T` tests; `Analyze Code / unit`, `integration`. #63's real inference is a prerequisite, fixtures alone are not real model evidence. |
| **Realtime, reliability** / 7 Binance disconnect | Given recorded missing final minutes during three-minute provider disconnect while projector/model fail separately, when ingestion resumes, then stale UI is signaled, gap backfills with zero missing/duplicate final keys, other symbol progresses and normal delivery returns to the existing 5 s bound. | Per-symbol source→commit→client timestamps, refetch revisions, `Analyze Code / integration`, `web`; extend #64's disconnect trial with concurrent new-role fault only. |
| **Observability, reproducibility** / 8 rank provenance | Given top-ranked context and new version of a child strategy/model, when leaderboard is read before/during/after projector outage, then source/projected revisions and staleness are exposed; each rank joins immutable experiment→children/version→dataset hash/range→costs/seed→engine/source digest→trades/metrics, and old result never silently rebinds. | Rank/read API and unique IDs, event/replay trace, before/after parity, `Analyze Code / unit`, `integration`, `docs`; code-content digest is not a Git SHA. |

### New failure matrix for the selected event path

| Given/When (inject at exact boundary) | Then (observable result) | Named evidence gate |
| --- | --- | --- |
| After experiment write but before outbox commit, rollback transaction | No accepted result or event/rank; one retried logical result after lease reclaim. | `Analyze Code / integration`: transactional database fixture and unique ID counts. |
| After PG commit, before Redis `XADD`, and after `XADD` before PG published mark | Experiment and outbox survive; relay resumes; possibly repeated event ID but one projected rank effect; outbox age decreases. | `Analyze Code / integration`: PG + Redis crash/restart and event-id ledger. |
| Projector dies after rank transaction but before `XACK`, then two projector replicas consume an out-of-order pair for same context | Stale work cannot overwrite latest revision; pending reclaim/recompute reaches source revision; no different-context blockage. | `Analyze Code / integration`: pending-list, context watermark, unchanged ties. |
| Redis unavailable/stream trimmed while N results commit | API shows committed experiments but stale ranks, bounded backlog, no false fresh status; on restoration or forced reconciliation every source revision eventually projected, no backtest rerun. | `Analyze Code / integration`, `web`: source vs projected ledger, downtime and recovery times. |
| Unknown event schema/poison event and PostgreSQL outage | Poison quarantined after bounded retries; unrelated contexts proceed, same context remains stale until repair. DB outage yields unavailable health, no ack, resumes after restore; no credential/raw-article logs. | `Analyze Code / integration`, `docs`: quarantine/redrive IDs, health/metrics and logs. |

**Performance honesty:** event-driven rank introduces eventual consistency and a write-amplified context rebuild. Measure whether per-context recomputation holds a long transaction; if it misses the proposed 10 s p95, profile/index/bound before adding a cache. A PG-only projector can meet all behavior with fewer moving parts and is the fallback if Redis overhead is unjustified. Cache-aside for the 5,000 reads/s exercise requires versioned full-context keys, fixed staleness budget, cold-cache stampede and Redis-outage fallbacks; not approved by adding Streams. Float accounting stays explicit: independent reversal/fees/short/forced-close/tie golden tests and error tolerance accompany a future Decimal decision; a precision rewrite requires a new engine version and old replay compatibility.

**Consumer independence:** run two projector replicas in one Redis consumer group, kill either and prove the other claims pending work while unrelated contexts keep advancing. This is independent process recovery, **not** two distinct business consumers or a second consumer group. A second group requires a named additional business effect, retention budget and its own lag/redrive test; an audit/notification service invented solely to showcase fan-out is out of scope.

## Implementation order and linked planning issues

Stages list **separately approvable changes**. V2.2 (#78) is complete; V2.3 (#79) is being verified in its own branch. Later stages remain plans, not approvals for code/schema/dependency changes. Required Actions checks must pass before implementation tasks can be checked.

1. **Keep baseline green:** finish existing #63 real model license/asset/inference/readback and #64 current correctness, substitution, fault and baseline measurements; resolve PR #75 through its own review. Do not modify their task files or claim that an open PR is merged. If prerequisite fails, scope later stages to recorded fixtures, never call them real inference or approved capacity.
2. **Substitution and deterministic parallel search (ADR-008):** approve indicator/generator registration shape and any migration, implement failing MACD and indexed-generator/architectural-edge fixtures; pin run identity. Add bounded reservation, staged outcomes, ordered acceptance and pause/stop recovery; compare W=1/W=4, including result parity and legacy serial rollback. New API/UI controls only after mockup approval; reuse backend defaults for demonstration if UI not approved.
3. **Atomic result/outbox and shadow projection (ADR-009):** add uniqueness/context revisions and outbox in same fenced result transaction; shadow a PostgreSQL-only projector and compare rank ordering to current synchronous writer on old/new contexts. No Redis required until shadow parity and restore/backfill work. Approve separate Redis dependency and budget/operational owner before next stage.
4. **Redis Streams consumer and cutover:** deploy relay plus independently restartable projector, quarantine/reconciliation and measured lag/health; compare PG-only variant; canary context ownership, then cut over without dual writers. Test all five failure rows and rollback from broker outage. Keep PG lease search and committed experiment lookup fully available if Redis dies; failure to beat cost/recovery threshold chooses the PG-only variant and is documented, not hidden.
5. **Isolated ML role and point-in-time strategy input:** after #63, move classification lease consumption behind bounded model process capacity, test one/two workers, failure isolation and honest unclassified state. Only after immutable as-of snapshot/first-seen and independent no-look-ahead golden tests, allow optional sentiment-context strategy; freeze analyzer/model/mapping/input hash in experiment. No sentiment-dependent search unless dataset/model availability and resource budget are approved.
6. **Defense freeze (coordinate #64):** one revision, repeated A/B/C and failure matrix, seven drivers/eight answers, source links, clean local Docker commands, seven passing Actions jobs and independently reviewed evidence. #64 owns final rehearsal; later issue contributors supply *new-stage evidence*, not another rehearsal issue. Document unmeasured 100,000/day, hosted auth, cache, Decimal and algorithm limitations honestly.

| Slice | Planning change | Linked issue | Boundary |
| --- | --- | --- | --- |
| V2.1 substitution and replay | [register substitutable research](../../openspec/changes/v2-register-substitutable-research/proposal.md) | [#77](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/77) | MACD/recorded adapter/indexed source and new-run lineage; extends, not repeats, #64 |
| V2.2 bounded search | [bound parallel search](../../openspec/changes/v2-bound-parallel-search/proposal.md) | [#78](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/78) | Ordered acceptance, finite W/G, pause/restart and serial fallback |
| V2.3 outbox and shadow | [commit result outbox](../../openspec/changes/archive/2026-12-28-v2-commit-result-outbox/proposal.md) | [#79](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/79) | Atomic result/event, PG-only shadow parity; no Redis |
| V2.4 recoverable projection | [project results via Streams](../../openspec/changes/archive/2027-01-02-v2-project-results-via-streams/proposal.md) | [#80](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/80) | Approval-gated Redis, single-writer canary and PG fallback |
| V2.5 isolated ML | [isolate model inference](../../openspec/changes/v2-isolate-model-inference/proposal.md) | [#81](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/81) | After #63; no new model packaging |
| V2.6 stage evidence | [verify architecture evolution](../../openspec/changes/v2-verify-architecture-evolution/proposal.md) | [#82](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/82) | [New-stage trial evidence](../operations/v2-architecture-evolution-evidence.md); #64 owns final defense |
| **V2.7 optional** | [add as-of sentiment strategy](../../openspec/changes/archive/2027-01-02-v2-add-asof-sentiment-strategy/proposal.md) | [#83](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/83) | Requires #63/V2.1/V2.5 and explicit eligibility gate; not a core-stage blocker |

## Operations and open approval decisions

| Boundary | Selected target / approval gate |
| --- | --- |
| Redis | **Selected for result delivery only** in stage 4, contingent on approved dependency/retention/ops budget and shadow comparison. PG-only projection remains viable alternate and rollback; Redis is never command/result authority. |
| ML | Isolated process role with PostgreSQL leased classification jobs and versioned output; model packaging/resource pins remain #63's approval. No new HTTP ML service or external inference required. |
| Authentication | Shipped trusted local single-user demo only. Owner-approved **V2.8 design**, not implementation: [threat model/negative gates](security-v2-8.md) and [ADR-010](adr/010-multi-user-security-proposal.md) specify OIDC, ownership, migration, limits and private projection. [#48](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/48) concerns deployment, not automatic authorization or public exposure. |
| Precision | Existing float engine + decimal candle source, independently assessed; no silent conversion. Versioned decimal/fixed-point regime only if golden discrepancy or product requirement justifies it. |
| UI | Any new progress/stale indicator requires approved Figma-importable mockup and record in [approvals](../design/approvals.md) before frontend implementation. Until then, prove projected lag via backend read/metrics without claiming browser support. |
| Architecture tests | Contract fixture plus forbidden dependency edge must fail pre-change/pass post-change in `Analyze Code / lint`, with behavior tests in `unit`/`integration`; do not create broad framework layers that the actual code cannot enforce. |

Every accepted stage must report failed/omitted trials, raw benchmark configuration, current versus target behavior and rollback rehearsal. **No planned V2.8 gate approves a migration, an identity provider account, a public endpoint, or a grade.**

### V2.8 security design review and linked planning changes (no runtime approval)

This is a **separate** security boundary, not a retroactive #80/#81/#82 task. No V2.8 tests have run or new behaviors shipped. [Six one-to-one linked change/issue pairs #99–#104](v2-8-security-plan.md#dependency-sequence-and-no-overlap-ownership) now plan the work and remain unchecked: #99–#100 @akus176, #101–#102 @longtoZ, #103–#104 @JakeConal, with an independent negative-path reviewer still required for #104. Keep all earlier teammate issue assignments/checklists unchanged. Required order below is dependency, not an estimated deadline or implementation approval:

1. **Identity and data inventory:** record issuer/redirect/origin policy, service principals, `0002`–`0012` table relationships, sensitive endpoints, existing data counts and legacy owner mapping; approve the OIDC vendor/tenant and migration consent separately. Contract scenarios: missing/wrong-audience/expired JWT denied with no data read; local trusted principal works only on loopback.
2. **Ownership and migration:** add audited opaque principal/role mapping, quarantined legacy owner, complete owner graph and service/DB policies, then owner-scoped REST list/detail/nested/mutation queries. Negative tests: foreign strategy/run/trade/trace IDs, cross-owner pages/counts, concurrent attribution, missing ownership and attempted role bypass; backfill hashes and old-result readability survive rollback.
3. **Submission/admission:** transactionally store owner-scoped idempotency receipt + accepted run/job, and per-owner/ global budgets/fairness. Negative tests: same-key concurrent repeat, changed-body conflict, before/after-commit crash, noisy tenant, exhausted capacity, retry without duplicated candidate/progress.
4. **Streams, rankings and WebSocket:** owner-tagged `ResultCommitted` lineage and per-owner context/revision at the PG shadow and any #80 cutover; one-use short-lived WS tickets, owner-filtered rank/job hints, authenticated refetch. Negative tests: two owners in same market context, duplicate/out-of-order/replayed events, expired ticket, foreign subscription, projector restart and Redis loss. Do not alter #80's own single-writer semantics.
5. **Deployment and independent review:** separate migration/API/worker/projector/ML credentials, private networks/Redis ACLs/TLS/rotation, #48 live-gate mapping and log redaction; test access denial, wrong secret, issuer outage, backup/restore and local-demo isolation. Run the normal seven Analyze Code checks on the final proposed implementation head **plus** independent multi-user negative tests and scoped live deployment review before any public enablement. Current CI passing is *not* evidence for these future controls.

### V2.3 (#79) local verification record — 2026-12-28

The approved additive `0012` migration keeps a per-context historical baseline count rather than
manufacturing historical `ResultCommitted.v1` timestamps. Indexed and serial accepted experiments
write pointer-only events and context revisions within their fenced result transactions; direct
persisted experiments advance source revisions without pretending to be search-run events. The
independent PostgreSQL projector owns only `shadow_leaderboard_entries`. The visible rank writer and
`GET /api/leaderboard` remain unchanged. `GET /api/leaderboard/shadow` reports source/projected
revisions, `stale`, explicit projection error, and a read-only comparison; it does **not** cut over
the browser. Stopping `shadow-projector` retains visible ranking and experiment reads; restarting
rebuilds from committed PostgreSQL data. Downgrade rejects discarding accepted revisions/events.

Local setup: Ubuntu 24.04 in WSL, Docker Engine 28.5.2, PostgreSQL 18.1 and the pinned Python 3.12
image. From this worktree, `make setup` was invoked but timed out during the unrelated web image
build; the validator and service images were built separately. The isolated Compose project used
`COMPOSE_PROJECT_NAME=csl79 HOST_BIND_IP=127.0.0.2` and
`COMPOSE_FILE=docker-compose.yml:/mnt/c/Users/ADMIN/AppData/Local/Temp/opencode/compose-79-network.yml`.
The second file is an external, temporary override that assigns a `10.222.79.0/24` bridge because
the default Docker pools were exhausted; create an equivalent unused subnet override before
repeating these commands. Run `docker compose up -d db db-bootstrap migrate`; run focused tests
through `docker compose --profile tools run --rm --no-deps validator /app/.venv/bin/python
-m pytest <test-path> -q -p no:cacheprovider`. No existing project/network was removed.

Observed focused evidence: `test_leaderboard.py` reported **12 passed in 13.44 s** before the
separate process-restart fixture was added; the rollback/retry fixture reported **1 passed in
3.63 s**; the projector process restart fixture reported **1 passed in 31.79 s**, including setup,
existing pending contexts, two process starts and shutdowns. After both additions, the scoped
leaderboard + rollback run reported **14 passed in 23.57 s**. The 1,000-context fixture has
1,000 completed trials (999 eligible rows) and projects; the 1,001-context fixture reports
`context_trial_limit_exceeded` with a stale revision and permits another context to advance.
Fresh `pytest tests/integration/test_leaderboard.py -q -p no:cacheprovider --durations=10`
reported **14 passed in 48.07 s**. Its call timings were **2.03 s** for 1,000 completed
experiments (999 eligible), **1.73 s** for the 1,001-experiment error/fairness fixture, and
**25.78 s** for two process starts and restart catch-up. These measurements include setup,
inserts, other pending contexts and assertions; they are **not** isolated per-projection
latency, throughput, speedup, or evidence for the proposed 100/1,000-evaluation A/B/C trials.

Failed attempts are retained: the first `make unit` under concurrent image builds reported
**298 passed, 3 failed** (trace-worker spawned-child readiness exceeded 10 seconds); the first
web build under concurrent Docker work reported **119 passed, 5 failed** (frontend/proxy
5-second test timeouts and one 8.346-second response against a 7-second bound). The first lint
run found a formatting error in the new shadow reader. Two more web image builds failed with
**116 passed/8 failed** and **120 passed/4 failed**; `make integration` also stopped at its
prerequisite web image build (**121 passed/3 failed**), before pytest ran. These failures are
not counted as passing gates; no unrelated tests or timeouts were changed. Another web image
build during concurrent local checks failed **31 passed/5 failed with 11 Vitest fork-start
errors**; it produced no web service image. An unchanged build without concurrent
checks also failed **29 passed/7 failed with 12 Vitest unhandled errors**, including
fork-start timeouts; no web service image was produced. A direct full backend
integration run against the isolated database reported **130 passed, 11 failed, 3 skipped in
419.34 s**: the `--no-deps` validator had no API/web services, and the new rollback fixture
left a queued run that interfered with other queue/trace tests. The fixture now cleans up its
own run, with the rollback/parallel-reservation sequence **2 passed in 10.01 s**; a fresh CI
database and services remain the full-suite gate. An isolated unit rerun was **301 passed
in 90.03 s**; Ruff checked and formatted 113 backend files, mypy checked 74 sources,
Import Linter kept both contracts, `make security` found zero high/critical dependency
findings, and `make docs` validated local links in 186 files. Seven exact-head
`Analyze Code` jobs are separate gates. No service-level latency or speedup claim follows
from this local record.

After the web build failed, `docker compose up -d --no-build --wait api` reported a
healthy API using the previously built image. Rebuilding the API and migration images
from the current worktree succeeded, but `docker compose up -d --build --wait api`
timed out after 600 s during migration-container recreation. The subsequent
`docker compose ps -a` could not reach WSL (`Wsl/Service/WSAETIMEDOUT`).
Neither a current-tree API health result nor a full suite run with both API and web
dependencies was obtained; these remain open verification gates.

Subsequent sequential verification recovered the `csl79` services: `docker compose build web`
passed all **124 Vitest tests** and built the Vite image. `docker compose up -d --no-build --wait web`
and the current-tree API both reported healthy. With both services running,
`make integration` completed with **138 passed, 3 failed, 3 skipped in 260.63 s**, so the
full integration gate **did not pass**. The candle-history boundary test expected the
2026-05-01 00:02 ETHUSDT 1m candle to be absent, but a read-only query of the retained
database found that row alongside 00:00 and 00:01. The two trace-worker readiness and
immutable-page publication tests also failed in the full run and **both failed again**
when run alone (**2 failed in 48.75 s**); the trace worker's readiness remained true
after a 21-second blocked database phase, and the requested trace remained pending past
the 15-second test limit. Their root cause is not established. No trace or candle
behavior or test assertions were changed under #79. These are unresolved local gate
failures; fresh exact-head CI integration evidence is still required before merge. After the
performance trials, the focused `test_leaderboard.py`, result-pointer rollback and parallel
out-of-order acceptance checks reported **16 passed in 19.62 s**, with the benchmark
worker and projector stopped to avoid competing with test jobs.

Bounded real-evaluation trials then ran sequentially through the packaged API, one worker and
the separate shadow projector, without changing the visible rank writer. The one-off driver
at `C:\Users\ADMIN\AppData\Local\Temp\opencode\csl79_benchmark.py` reused
`scripts/pre_v2_baseline.py`'s seed 42, `history(length)` and pinned strategy definitions
and `scripts/pre_v2_search.py`'s `prepare`/`run_trial`. It was invoked inside the validator
using the isolated Compose environment above:

```sh
docker compose --profile tools run --rm --no-deps \
  -v /mnt/c/Users/ADMIN/AppData/Local/Temp/opencode:/evidence \
  validator /app/.venv/bin/python /evidence/csl79_benchmark.py
```

The raw JSON record remains at
`C:\Users\ADMIN\AppData\Local\Temp\opencode\csl79-search.json` (local artifact, not
committed). Each distinct BTCUSDT 1m context began with **zero** completed
experiments; 100-case trials submitted one 100-candidate run per context with a 240 s
deadline, and 1,000-case trials submitted two independent 500-candidate runs per context
with a 900 s deadline. The contexts differed by final candle count (and hence end time);
no context was reused or advanced past 1,000 completed experiments.

| Evaluations/context | Final candles | Search elapsed (s) | Throughput (evaluations/s) | Chart / visible rank p95 (s) | Source/projected | Staged parity |
| ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| 100 | 130 | 27.93 | 3.580 | 0.164 / 0.731 | 100/100 | true |
| 100 | 131 | 23.16 | 4.318 | 0.174 / 0.575 | 100/100 | true |
| 100 | 132 | 23.05 | 4.338 | 0.186 / 0.540 | 100/100 | true |
| 1,000 | 210 | 306.31 | 3.265 | 0.189 / 0.647 | 1,000/1,000 | true |
| 1,000 | 211 | 280.84 | 3.561 | 0.143 / 0.640 | 1,000/1,000 | true |
| 1,000 | 212 | 284.29 | 3.518 | 0.131 / 0.616 | 1,000/1,000 | true |

Dataset SHA-256 by candle count: 130 =
`ef0ae6248f2a8dbed4bddf060b12316b6ae7b431fc8effe18bee7fefe0244749`;
131 = `2d5009ec4d7d55449bbaf4684906ca8ad3392e2b5912e1a0f0bddc44af9039ef`;
132 = `2fbe2c875f07abaa8821c54e5b3e5ba3f360373cc6e324ddde09337b0bc27df5`;
210 = `f38e2b91a1cbe41f625fe373307b7921d330874b0ec15b14e19bac6ac16de04d`;
211 = `ecbd10c85bb711b4a792a98c25b6caf87a681d8ddfbbfa914d3db7bf3b0a16fd`;
212 = `70fc3f29a28be661c399d224895c1dc45c3cb69161070f2451b4825c6728d647`.

All six runs ended `complete` with zero failed/remaining jobs and zero HTTP request errors.
Each staged endpoint returned HTTP 200, `stale=false`, `error=null` and
`comparison.matches_visible=true`; revisions caught up within the driver's bounded
post-run wait. The largest sampled PostgreSQL lock-wait backend count was **one**.
These are actual search evaluations on **deterministic synthetic candles**, not market
replays or isolated projector-only timings. There is no before/after control or
statistical speedup claim, no 1,001-evaluation runtime trial, and no capacity/SLO
inference. The separate 1,001-context rejection fixture is the safety-bound test;
full integration and exact-head CI remain open gates.
