# V2.6 architecture evolution verification evidence (issue #82)

Verification record for [issue #82](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/82) and OpenSpec change `v2-verify-architecture-evolution`.
No runtime behavior, dependency, public API, schema, or CI workflow was modified.
Baseline existing-engine goldens and the final consolidated defense rehearsal remain owned by [#64](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64) (whose task 3.2 remains unchecked in [`verify-research-release/tasks.md`](../../openspec/changes/verify-research-release/tasks.md)).

## Submitted revision and reproducible environment

- **Submitted base revision:** `89ada9bca4ac4c09cb62fcbff6c0e9bbc98e0ca7` (`main`, including V2.1–V2.5, V2.7, V2.8 #99–#104, and #80).
- **Timestamp (UTC):** `2027-01-02T15:42:26+00:00` through `2027-01-02T16:03:38+00:00`.
- **Container / runtime versions:**
  - Host: Windows 11 + Docker Desktop (`16` logical processors, `15.7 GB` RAM)
  - Docker Engine `29.9.2`, Docker Compose `v5.6.1`
  - Python `3.12.16`
  - PostgreSQL `18.1 (Debian 18.1-1.pgdg12+2)` at Alembic revision `0018_streams_result_projection`
  - Redis `7.4.12` (`redis:7.4-alpine`)
- **Isolation & reproducibility commands:**
  1. Generate local-only `.env` secrets via `make setup` (never committed).
  2. Start isolated stack: `COMPOSE_PROJECT_NAME=csl82 HOST_BIND_IP=127.0.0.82 API_HOST_PORT=18082 docker compose up -d --wait --wait-timeout 90 db db-bootstrap migrate redis api worker`
  3. Scale workers for parallel trials: `SEARCH_CANDIDATE_WINDOW=4 docker compose up -d --no-build --scale worker=3 --wait --wait-timeout 90 api worker`
  4. Restore disposable state and worker counts after trials: `COMPOSE_PROJECT_NAME=csl82 docker compose --profile tools down -v`

## Task 1.1 — Frozen A/B candidate trials

All trials used deterministic `BTCUSDT` `1m` candles from `scripts/pre_v2_baseline.py` (`SEED=42`), authenticated via the synthetic OIDC issuer (`synthetic-researcher`) with owner-scoped strategy definitions (`POST /api/strategy-definitions`) and `Idempotency-Key` headers.

### Trial A: 100 actual evaluations (1 run, 3 trials per configuration)

| Variant | Candles | Dataset SHA-256 | Elapsed (s) | Succeeded / Failed / Discarded | Unique experiments | Job p50 / p95 / max (s) | LB p95 / Chart p95 (s) | HTTP errors | Max PG lock waits |
| --- | ---: | --- | ---: | --- | ---: | --- | --- | ---: | ---: |
| `W=1`, 1 worker (1) | 150 | `b77ea3dd1ca7bcfccd414f783fc8fc2ede1fafec409626ebb1a16e4a54f8eec7` | 13.220 | 100 / 0 / 0 | 100 | 0.0832 / 0.1151 / 0.2293 | 0.1075 / 0.1232 | 0 | 0 |
| `W=1`, 1 worker (2) | 151 | `a475e8437b78df817ad18902de46dd2e875fc4872d5df7938e0e9ba48284d12a` | 12.296 | 100 / 0 / 0 | 100 | 0.0796 / 0.1062 / 0.1196 | 0.0456 / 0.0638 | 0 | 0 |
| `W=1`, 1 worker (3) | 152 | `43bb1cf370d9c006f366c002185f9bd12029bc2da72474bcd43faeac05c226ac` | 11.908 | 100 / 0 / 0 | 100 | 0.0808 / 0.1069 / 0.1335 | 0.0432 / 0.0497 | 4 | 0 |
| `W=4`, 3 workers (1) | 153 | `cb19f88d7a284db5b1a7f5d4b7bd3f20084de44ffa8931e3f715e795551a8f38` | 15.790 | 100 / 0 / 0 | 100 | 0.0802 / 0.1115 / 1.6455 | 0.0987 / 0.0582 | 0 | 0 |
| `W=4`, 3 workers (2) | 154 | `ee706924c3a564009f056a8d88fa19bf90bb52f22233c127a9c339cc2e428fb0` | 12.213 | 100 / 0 / 0 | 100 | 0.0865 / 0.1131 / 0.1398 | 0.1478 / 0.0639 | 0 | 0 |
| `W=4`, 3 workers (3) | 155 | `bb6c10e4c696d36c4058075ac1041ee8481d5b3ef90bbd21f3d4370ac6aae96e` | 12.704 | 100 / 0 / 0 | 100 | 0.0882 / 0.1163 / 0.1352 | 0.0570 / 0.0531 | 9 | 0 |

### Trial B: 1,000 actual evaluations (2 concurrent 500-candidate runs, `W=4`, 3 workers)

| Candles | Dataset SHA-256 | Elapsed (s) | Throughput (eval/s) | Succeeded / Failed / Discarded | Unique experiments | Job p50 / p95 / max (s) | LB p95 / Chart p95 (s) | HTTP errors | Max PG lock waits |
| ---: | --- | ---: | ---: | --- | ---: | --- | --- | ---: | ---: |
| 210 | `f38e2b91a1cbe41f625fe373307b7921d330874b0ec15b14e19bac6ac16de04d` | 88.450 | 11.31 | 1,000 / 0 / 0 | 1,000 | 0.1294 / 0.1834 / 0.8657 | 0.0830 / 0.0815 | 63 | 0 |

**Observed limits and omissions in Task 1.1:**
- Identity reconciliation succeeded (`100/100` unique experiments in every Trial A run; `1,000/1,000` in Trial B; zero missing or duplicate rows).
- On a single 100-candidate run, `W=4` with 3 workers (`12.21–15.79 s`) did not beat `W=1` with 1 worker (`11.91–13.22 s`) because ordered prefix staging and per-job PostgreSQL polling overhead dominate short 150-candle backtests; `W=4` + 3 workers showed its benefit on concurrent Trial B (`88.45 s` for 1,000 evaluations vs ~`280–306 s` in single-worker #79 runs).
- Trial B was executed once rather than 3 repeated runs to keep local disposable runtime bounded; polling HTTP errors (`4` in A-W1-3, `9` in A-W4-3, `63` in B) occurred on concurrent read polls during worker saturation and are reported without filtering.

## Task 1.2 — Burst C (PG-only vs Redis Streams and fault isolation)

Executed a `2 × 100` concurrent submission burst (`W=4`, 3 workers) on two fresh contexts:
- **PG-only context (`148` candles, SHA-256 `2903164b5cb86ccab2cfb29727e0b10c9e4ddebb6f2e91c2aea8efcf68804b1b`):** completed `200/200` evaluations (`0` failed, `0` discarded, `200` unique experiments) in `11.214 s` (job p50 `0.0762 s`, p95 `0.1151 s`, LB p95 `0.1240 s`, chart p95 `0.0677 s`, `0` HTTP errors, `0` PG lock waits).
- **Redis Streams projector context (`149` candles, SHA-256 `fd71e50385126a730f791d7fcd98d33efc645e8b8ee99c9468607c690485b009`):**
  1. Seeded 1 baseline experiment, reconciled, and cut over writer ownership via `switch_context_writer(..., "projector")`.
  2. Submitted the `2 × 100` burst while the Streams projector was stopped (simulated projector outage). An immediate burst without spacing hit the per-owner admission rate limit (`HTTP 429 Too Many Requests`, verifying #101 burst protection); after spacing past the window, all `200/200` evaluations completed in `9.507 s` (job p50 `0.0623 s`, p95 `0.0867 s`, LB p95 `0.3272 s`, chart p95 `0.1116 s`, `0` HTTP errors, `0` PG lock waits).
  3. **During projector outage:** `GET /api/leaderboard` returned `X-Leaderboard-Source-Revision: 201`, `X-Leaderboard-Projected-Revision: 1`, `X-Leaderboard-Stale: true` (honest stale signal, no false fresh status), while `GET /api/candles` returned `HTTP 200` independently. *(Note: the ad-hoc driver probed `POST /api/backtests` which returned `HTTP 404` because the route is not named `/api/backtests`; independent backtest/search progress was verified by the 200 search evaluations completing while the projector was down.)*
  4. **Catch-up repair:** Starting `OutboxRelay` + `StreamsProjector` relayed `3,004` queued outbox events (including prior trial backlog in the disposable DB) and projected `3,204` stream entries in **`18.1484 s`**, restoring `X-Leaderboard-Source-Revision: 201`, `X-Leaderboard-Projected-Revision: 201`, `X-Leaderboard-Stale: false`.
  5. **Model/feed fault isolation:** Covered by shipped integration tests in [isolated model worker](model-inference-worker.md) (`backend/tests/integration/test_model_worker.py` and `test_news_run_once.py`), not re-run with live FinBERT assets in this disposable `csl82` stack (no local model cache mounted).

## Task 1.3 — Read throughput, provenance, and scale limits

Measured context-scoped `GET /api/leaderboard` bursts with OIDC Bearer auth against the single `csl82-api-1` uvicorn container:

| Target rate | Duration (s) | Requests | Achieved req/s | HTTP 200 / Errors | Latency p50 / p95 / max (ms) | Provenance headers sample |
| ---: | ---: | ---: | ---: | --- | --- | --- |
| 100 req/s | 14.595 | 501 | 34.3 | 501 / 0 | 1559.21 / 2747.87 / 3077.90 | `source=100`, `projected=0`, `stale=true` |
| 1,000 req/s | 95.986 | 3,001 | 31.3 | 3,001 / 0 | 15835.72 / 28225.74 / 31335.60 | `source=100`, `projected=0`, `stale=true` |

**Explicit limits (no extrapolated capacity claims):**
- **5,000 reads/s:** Not achieved or claimed. A single un-cached uvicorn worker saturated at **31.3–34.3 req/s** with `p95 = 2.75 s` at 100-req/s burst and `28.23 s` at 1,000-req/s burst. Achieving 1,000–5,000 reads/s requires horizontal API scaling and an approved read-cache design (not present here).
- **100,000 backtests/day (~1.16 evals/s steady):** Trial B measured `11.31 evals/s` on 150–210-candle synthetic `1m` BTCUSDT slices across 3 workers (`W=4`), which exceeds `1.16 evals/s` *only* for those short synthetic slices; a sustained 24-hour run on 30-day (`43,200`-candle) datasets was **not** executed and is not claimed.

## Task 2.1 — Seven quality drivers and eight course questions

Architecture-specific V2 evidence supplements (and does not replace) [#64](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64)'s baseline goldens and final defense rehearsal, tracked in [defense evidence](../architecture/defense-evidence.md) and [refinement verification](../architecture/refinement-verification.md).

| Driver / §40 question | Shipped V2 architecture evidence | Remaining limits / #64 handoff |
| --- | --- | --- |
| **Modifiability, maintainability** / 1 MACD | Registered strategy catalog & indicator dispatch verified in [#64 substitution acceptance](substitution-acceptance.md) and `backend/tests/integration/test_substitution_acceptance.py`; Import Linter architectural edges enforced in `Analyze Code / lint`. | #64 owns baseline MACD golden; trace overlay UI requires separate mockup approval. |
| **Modifiability, maintainability** / 2 generator | Bounded `W=1`/`W=4` reservation, ordered prefix acceptance, and deterministic replay verified in [#78 bounded-search record](issue78-bounded-search.md) and `backend/tests/integration/test_search_queue.py`. | Public API still defaults to random generator; user-selectable generator algorithms remain out of scope. |
| **Modifiability** / 3 provider | Recorded second-format normalization and finality/gap checks verified in [#64 substitution acceptance](substitution-acceptance.md). | No live second exchange connection or production swap measured. |
| **Scalability, performance** / 4 100,000 backtests | Task 1.1 & 1.3 above (`11.31 evals/s` on 210-candle Trial B; `31.3–34.3 req/s` single-API read saturation) plus [#78 bounded-search record](issue78-bounded-search.md). | No sustained 24h 30-day-dataset soak and no 5,000-read/s cache; 100,000/day capacity is not claimed. |
| **Reliability** / 5 news outage | Isolated `model-worker` lease/retry & unclassified-honesty controls in [#81 isolated model worker](model-inference-worker.md) and `backend/tests/integration/test_model_worker.py`. | Live FinBERT asset cache was not mounted in `csl82`; #63 owns real-model acceptance. |
| **Reliability, modifiability** / 6 model swap | Immutable `(news_id, model_version, mapping_version)` identity and as-of replay verified in [sentiment runtime](sentiment-runtime.md) and `backend/tests/integration/test_asof_sentiment_experiment.py`. | Real-model cold-start/RSS depends on #63's prepared asset cache. |
| **Realtime, reliability** / 7 Binance disconnect | Independent chart progress (`GET /api/candles` `HTTP 200`) during projector outage in Task 1.2, plus #64 gap/reconnect tests in [pre-V2 benchmark](pre-v2-benchmark.md). | #64 owns live-ingest gap/reconnect baseline; UI stale banner awaits Figma mockup approval. |
| **Observability, reproducibility** / 8 rank provenance | `X-Leaderboard-Source-Revision`, `X-Leaderboard-Projected-Revision`, `X-Leaderboard-Stale` headers and `18.15 s` catch-up repair verified in Task 1.2, `backend/tests/integration/test_streams_projection.py`, and [service isolation](service-isolation.md). | Multi-user public enablement remains fail-closed pending #104 independent review and #48 Azure gate ([multi-user security verification](multi-user-security-verification.md)). |

## Task 2.2 — Disposable state cleanup

After all trials completed, `COMPOSE_PROJECT_NAME=csl82 docker compose --profile tools down -v` removed all `csl82` containers, volumes (`csl82_postgres-data`, `csl82_issuer-certs`), and networks (`csl82_default`). No temporary benchmark scripts or probes remain in the repository.
