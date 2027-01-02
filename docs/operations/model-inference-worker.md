# Isolated model classification worker

Operator and evidence record for issue #81 (OpenSpec change
`v2-isolate-model-inference`). Classification no longer runs inside the periodic `lab.worker`
loop. Stored pending articles are consumed by a separately restartable process role,
`python -m lab.model_worker`, using the model runtime, pins, and read-only asset cache approved
under issue #63 ([sentiment runtime](sentiment-runtime.md)).

No new dependency, model asset, public HTTP route, or UI change is introduced. The additive
`0016_classification_jobs` migration stores leased classification jobs. After
`0017_service_privileges`, the optional model workload uses the scoped `lab_model` role instead of
the removed shared `lab_app` runtime role; the complete role boundary is documented in
[service isolation](service-isolation.md).

## Bounded work and storage contract

- Collection persists articles in `news_items` before classification; the model worker discovers
  pending `(news_id, model_version, score_mapping_version)` identities and inserts at most
  `CLASSIFICATION_BATCH_LIMIT = 10` jobs per cycle.
- One worker process claims one job at a time (concurrency 1) with a 30-second lease and increments
  `lease_generation` on every claim. A claim only matches the worker's own model/mapping identity.
- A completion or failure is accepted only while the caller still owns the unexpired lease and
  generation. Expired leases are reclaimed by another worker; the stale worker's write is rejected.
- A failed attempt is retried after 5 seconds, then 30 seconds; after 3 attempts the job is marked
  `failed` and becomes retryable again after 300 seconds (bounded retry without a tight loop).
- Results keep the existing `(news_id, model_version, score_mapping_version)` primary key and
  `ON CONFLICT DO NOTHING`; an existing prediction is never overwritten and a duplicate completion
  is reported separately. A failed or interrupted article remains unclassified: no neutral score is
  fabricated.
- `docker-compose.yml` adds a `model-worker` service under the `sentiment` profile using the
  existing `sentiment` image target, read-only rootfs, read-only `/models`, `HF_HOME=/models`,
  `HF_HUB_OFFLINE=1`, `mem_limit: 2g`, and `cpus: 1.0`.

## Run and inspect

Prerequisites: the prepared read-only model cache from
[sentiment runtime](sentiment-runtime.md#local-asset-delivery) and the project database migrated
to `0016_classification_jobs`.

```bash
make build
export SENTIMENT_MODEL_CACHE=/absolute/path/to/prepared-cache
docker compose --profile sentiment up -d model-worker
docker compose --profile sentiment exec model-worker python -m lab.model_worker --check
docker compose --profile sentiment exec model-worker python -m lab.model_worker --check-live
docker compose --profile sentiment logs --follow model-worker
```

`--check` requires a ready socket (database evidence and the last model attempt did not fail);
`--check-live` accepts an alive event loop even when readiness is false. Both probes return
non-zero without a traceback when no worker is running or `DATABASE_URL` is absent. Readiness
becomes false after a model failure (`model_assets_unavailable`, `model_runtime_missing`,
`invalid_model_output`, or `unexpected_error`) and returns true after a later successful
classification.

The last stdout lines are bounded JSON events (`model_worker_started`, `model_classification_cycle`,
`model_worker_stopped`) with `model_version`, `score_mapping_version`, `enqueued`, `attempted`,
`classified`, `duplicates`, `failed`, `lease_lost`, bounded `failure_categories`, and `backlog`
counts. Article text, feed URLs, credentials, and exception messages are never logged.

`GET /metrics` keeps the existing queue series and adds measured classification series:
`csl_classification_jobs{state=...}`, `csl_classification_unclassified_articles`,
`csl_classification_oldest_ready_job_age_seconds`, and bounded
`csl_classification_failure_jobs{failure_category=...}`. A database error still returns HTTP 503
rather than zeroes.

## Rollback and old-role recovery

1. Stop the model worker: `docker compose --profile sentiment stop model-worker`.
   The periodic `lab.worker` keeps RSS collection; its old in-process Gemini classification call
   has been removed.
2. Stored `news_items`, `sentiment_results`, and `classification_jobs` rows are untouched.
   Starting the previous worker image restores only collection/old behavior; it does not erase
   classifications and the unique result identity prevents a second prediction for the same
   article/model/mapping identity.
3. Restart the model worker with `docker compose --profile sentiment up -d model-worker`.
   Any running job left by a killed process keeps its lease until expiry, then another worker
   reclaims it with a higher generation; stale completion is fenced and the final row count stays
   one per identity.

## Real-model one/two process comparison (task 2.1)

Measured separately from fixtures on 2027-01-01 using the approved #63 runtime pins and prepared
cache. The source tree at commit `b5d69d9d475235d14195018976dc599c5c4cc9ce` was mounted read-only at
`/app/src` with `PYTHONPATH=/app/src` into the approved `csl-issue63-sentiment:local` image
(`sha256:dc2bc410a1374f79aeb293573993010a58bb0c4ae0c0ec2696188d5ba3379ec1`); the model cache was
mounted read-only at `/models`. This uses the approved image's pinned packages (`torch==2.16.0`
CPU, `transformers==5.27.1`, FinBERT commit `4556d13015211d73dccd3fdd39d39232506f3e43`) without
downloading or changing weights.

**Host settings:** Ubuntu 24.04.4 LTS in WSL2, kernel `6.6.87.2-microsoft-standard-WSL2`,
11th Gen Intel Core i5-11400H, 4 vCPU, 12,971 MiB visible memory, Docker 29.5.3. Database:
disposable PostgreSQL 18.1 database `issue81_evidence` migrated to `0016_classification_jobs`.
Worker containers used `--memory 2g --cpus 1 --read-only --tmpfs /tmp --cap-drop ALL
--security-opt no-new-privileges:true`, `HF_HOME=/models`, `HF_HUB_OFFLINE=1`, and read-only source
and cache mounts. Durations use the host monotonic clock (WSL wall-clock jumps were observed, so
container/DB wall timestamps were not used for elapsed time); cold start is measured from the
worker start command to the first stored classification observed by polling, including container
startup, model load, first inference, and polling granularity.

**Fixed article inputs:** 12 deterministic SEC-style BTC/ETH headline/body fixtures inserted into
`news_items` with fixed UUIDs and publication times (4 negative, 3 neutral, 5 positive results).
No live feed or provider call was made. Each scenario started from an empty evidence database
(`unclassified=12`, `queued=0`).

| Scenario | Initial backlog | First-result snapshot | Final backlog | Cold start to first stored result | Drain from start / from first result | Peak cgroup memory | Results split |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 process | 12 unclassified, 0 jobs | 11 unclassified, 8 queued, 1 running, 1 succeeded | 0 unclassified, 12 succeeded, 0 queued/running/failed | 9.844 s | 13.815 s / 3.971 s | 633.8 MiB | 12 classified by one worker |
| 2 processes | 12 unclassified, 0 jobs | 8 unclassified, 6 queued, 2 running, 4 succeeded | 0 unclassified, 12 succeeded, 0 queued/running/failed | 9.505 s | 11.481 s / 1.976 s | 509.4 MiB and 419.9 MiB | 6 + 6 classified |

Stored version IDs in both runs: model `ProsusAI/finbert@4556d13015211d73dccd3fdd39d39232506f3e43`,
score mapping `v1`; duplicate result keys `0`; identical label/score distribution in both runs
(NEGATIVE 4, NEUTRAL 3, POSITIVE 5). These are observed counts on this host and fixed 12-article
batch, not a throughput, capacity, or SLO claim; two processes reduced the small batch drain time
slightly while cold-start contention was similar, and the model processes stayed within their
memory/CPU caps.

## Fixture and failure evidence (separate from real inference)

The following checks use deterministic `FixedSentimentAnalyzer` fixtures and `httpx.MockTransport`
(no real model or external provider call) and run in `Analyze Code / unit` and
`Analyze Code / integration`:

- `backend/tests/unit/test_model_classification.py`: bounded batch size, unavailable-model
  unclassified outcome with no neutral substitute, duplicate/lease-lost completion accounting,
  bounded failure categories.
- `backend/tests/integration/test_model_worker.py`: lease expiry and stale-generation rejection,
  duplicate-version immutability, unavailable-model bounded retries and recovery, killed model
  process reclaim while provider timeout, four chart contexts, technical backtest and search
  admission continue, and rollback/reclaim without double classifications.
- `backend/tests/unit/test_worker_health.py`, `test_metrics.py`, `test_config.py`: model failure
  readiness gate, classification metric labels, and pinned active model selection.
