# Local operations runbook

This runbook covers the local Docker Compose scaffold. It does not define Azure deployment or production rollback; the Azure topology and deployment controls remain approval-gated.

For the Azure deployment workflow, see [Azure deployment](azure-deployment.md).

## Multi-user security gate

Public multi-user ingress remains disabled. [Service privilege and transport isolation](service-isolation.md) records the #103 workload role matrix, scoped secrets, TLS/origin policy and tests; the [multi-user security verification report](multi-user-security-verification.md) records the earlier negative-path matrix and fail-closed decision until exact-head CI, an independent negative-path review, and #48 live deployment evidence are complete. The loopback trusted demo remains separate.

## Start and inspect

From Ubuntu/WSL at the repository root:

```bash
make setup
make up
make status
curl -fsS http://127.0.0.1:8000/healthz
curl -fsS http://127.0.0.1:8000/readyz
curl -fsS http://127.0.0.1:8000/metrics
```

`/healthz` reports API process liveness. `/readyz` reports PostgreSQL readiness and is the API Compose health check. The worker Compose health check asks the running worker for readiness. Inspect detailed service output with `docker compose logs --follow api worker db`.

```bash
docker compose exec worker python -m lab.worker --check
docker compose exec worker python -m lab.worker --check-live
```

Both probes contact the worker event loop over a private Unix socket, with a 2-second
communication timeout; they do not open an independent PostgreSQL connection. Readiness requires
initialization, valid job ownership, and successful worker-owned database evidence within
20 seconds. A dispatch/database operation stalled for more than 20 seconds is not ready even
if lease renewal still succeeds. Idle polling and legitimate CPU work with fresh evidence
remain ready. A stopped event loop fails both probes; stale/failed database evidence can fail
readiness while liveness still succeeds. Shutdown immediately disables readiness and stops
new dispatch, preserving existing trace termination and candidate draining; probes fail after
exit. Docker health status alone does not restart an unhealthy running container.

The seven operational gaps and detailed Agent/Human action items are tracked in
[issue-13-tracker.md](issue-13-tracker.md). The worker probe does not introduce a hard search
candidate deadline or guarantee bounded candidate draining.

API request logs are JSON lines on standard output. They include a bounded request ID, method, route template, status code, and duration; query strings and request bodies are excluded. A valid `X-Request-ID` containing 1-64 ASCII letters, digits, `.`, `_`, or `-` is retained and returned. Invalid or missing values are replaced with a generated UUID. Worker logs include the job ID and the fixed `worker_id` and `job_class` fields where available; search jobs also include `run_id`. Candidate completion logs include the job and experiment IDs. Trace-child failures use the same JSON format and job/experiment correlation, without a run ID. Arbitrary logging extras, job payloads, credentials, and raw DSNs are not serialized.

`/metrics` exposes measured queue depth by job class and state, oldest ready-job age, total attempts by class and state, candidate outcome failures, infrastructure/job failures, and terminal execution-duration histograms. Labels are limited to fixed job classes, states, and outcomes; run, job, experiment, and request IDs are never labels. Candidate evaluation outcomes with a recorded failure are distinct from jobs terminally failed by worker or infrastructure errors. Retries waiting for Resume count toward queue depth, but not ready-job age. A database error returns HTTP 503; it is not rendered as zero queue activity.

The snapshot includes search jobs and the separate trace queue under `job_class="trace_build"`.
Trace retries waiting for `run_after` count as queued, but not ready. Once due, ready-job age
uses the original row creation time, including time before a later explicit request generation.
Available and handled unavailable trace results count as succeeded jobs with outcome `success`;
terminal worker/deadline failures use `infrastructure_failure`. Trace jobs do not count as
candidate failures. Durations measure the last recorded execution attempt with both timestamps,
not time across all retries. A preflight `trace_limit_exceeded` result has no execution duration,
even if a reused record retains older timestamps.

These are measurements of retained records, not lifetime totals: explicitly requesting a new
trace generation can reset attempts and remove its previous terminal count and histogram
observation. The attempt metric includes initial claims as well as retries.

### Deferred operational signals and sentiment inference

`/metrics` currently exposes the measured PostgreSQL queue/job signals above plus the bounded
classification backlog/failure series for the isolated model worker. Candle ingestion, reconnect
and gap measurements, experiment duration, provider news counts, and WebSocket-client counts remain
deferred until ownership, labels, and a storage/exposition boundary are separately approved; do not
interpret them as measured zeroes.

Runtime sentiment inference is isolated in the separately started `model-worker` process role
(issue #81). The periodic `lab.worker` only collects and persists RSS articles; it no longer
classifies in-process. The model worker uses the approved #63 runtime pins and read-only asset
cache; see [the isolated model worker](model-inference-worker.md) for the job lease/retry
contract, health probes, metrics, rollback, and real-model evidence. A deployment without the
prepared model cache leaves articles unclassified and reports the failure honestly instead of
inventing a neutral score. The #63 one-shot operator pass remains available as documented under
[Run the pinned sentiment pass](#run-the-pinned-sentiment-pass-issue-63-tasks-1223) below.

## Run the isolated model worker (issue #81)

Prerequisites: the approved packages and prepared read-only cache from
[sentiment runtime](sentiment-runtime.md#local-asset-delivery). The additive
`0016_classification_jobs` migration creates the leased job table; `make build` builds the
`sentiment` and `model-worker` services from the same isolated image target.

```bash
make build
export SENTIMENT_MODEL_CACHE=/absolute/path/to/prepared-cache
docker compose --profile sentiment up -d model-worker
docker compose --profile sentiment exec model-worker python -m lab.model_worker --check
curl -fsS http://127.0.0.1:8000/metrics | grep csl_classification_
```

The service is capped at `mem_limit: 2g` and `cpus: 1.0`, processes one job at a time, claims at
most 10 pending jobs per cycle, and renews work only through the database lease/generation fence.
`/metrics` reports job states, unclassified article count, oldest ready age, and bounded failure
categories; `GET /metrics` still returns 503 on database errors rather than zeros. To roll back,
stop `model-worker` (`docker compose --profile sentiment stop model-worker`); stored articles,
results, and job rows remain and the previous worker role can be started without erasing
classifications. See [the isolated model worker](model-inference-worker.md#rollback-and-old-role-recovery)
for the full rollback and lease-reclaim procedure.

## Prepare the pinned historical demo (issue #62, tasks 1.1–1.3)

This is **operator tooling for a disposable database**, not an ingestion backfill,
upload endpoint or production maintenance command. It imports only BTCUSDT/5m,
2026-01-01 00:00 through 2026-03-31 23:55 UTC inclusive. It does not insert minute
candles or move the live minute cursor. Keep API/live writers stopped during the
cursor comparison; normal live ingestion otherwise advances that cursor.

Prerequisites: an Ubuntu/WSL checkout on the Linux filesystem, Docker Compose,
Python 3.12, network access for pinned images/dependencies and the three Binance
monthly spot archives plus their `.CHECKSUM` sidecars. Download from
`https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/`, filenames
`BTCUSDT-5m-2026-01.zip`, `BTCUSDT-5m-2026-02.zip`, `BTCUSDT-5m-2026-03.zip`
and each filename followed by `.CHECKSUM`. The command verifies the
[original archive pins and canonical hash](../design/review/historical-overlay-trace-acceptance.md#pinned-dataset);
do not substitute another source, edit a checksum, or generate replacement bars.

From the checkout root, use a **new project and empty volume**, never an existing
deployment's project name, credentials or `DATABASE_URL`:

```bash
export COMPOSE_PROJECT_NAME="csl-history-demo-$(date -u +%Y%m%d%H%M%S)"
export HOST_BIND_IP=127.0.0.62  # first confirm this loopback address/ports are unused
if docker volume inspect "${COMPOSE_PROJECT_NAME}_postgres-data" >/dev/null 2>&1; then
  echo "Refusing to reuse an existing demo volume" >&2; exit 1
fi
umask 077
demo_env=$(mktemp)
python3 - <<'PY' > "$demo_env"
import secrets
for key in (
    "DB_ADMIN_PASSWORD",
    "DB_API_PASSWORD",
    "DB_SEARCH_PASSWORD",
    "DB_PROJECTOR_PASSWORD",
    "DB_MODEL_PASSWORD",
    "DB_MIGRATION_PASSWORD",
    "DB_FIXTURE_PASSWORD",
):
    print(f"{key}={secrets.token_hex(32)}")
PY
compose=(docker compose --env-file "$demo_env")
archives=/absolute/path/to/verified-binance-archives
"${compose[@]}" up -d --wait --wait-timeout 90 db
"${compose[@]}" build api migrate
"${compose[@]}" --profile tools build validator
"${compose[@]}" run --rm migrate
# No API or worker is running. The first invocation must commit the entire range;
# the second must accept identical rows without duplicates.
for attempt in 1 2; do
  "${compose[@]}" --profile tools run --rm --no-deps \
    --volume "$archives:/archives:ro" validator /app/.venv/bin/python \
    /workspace/backend/prepare_history.py --archive-dir /archives --confirm-isolated
done
"${compose[@]}" exec -T db psql -U postgres -d crypto_strategy_lab -c \
  "SELECT count(*), bool_and(is_final), min(open_time), max(open_time)
   FROM candles WHERE symbol='BTCUSDT' AND timeframe='5m'
   AND open_time BETWEEN '2026-01-01 00:00Z' AND '2026-03-31 23:55Z';"
```

Both JSON reports must show `rows: 25920` and canonical hash
`60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`.
SQL must show 25,920 final rows and the exact bounds above. All source validation
finishes before connecting. The import uses one transaction, does not overwrite
conflicts, verifies complete readback before commit, and rolls back all its new rows
on mismatch. Existing conflicting rows are preserved. A five-second lock wait fails
rather than waiting indefinitely; do not run against a live database.

For real command/cursor acceptance, run this **before starting the demo API**:

```bash
"${compose[@]}" --profile tools run --rm --no-deps \
  --volume "$archives:/archives:ro" -e BINANCE_ARCHIVE_DIR=/archives validator \
  /app/.venv/bin/python -m pytest -q -s -p no:cacheprovider \
  tests/integration/test_history_preparation.py::test_pinned_preparation_command_preserves_cursor
"${compose[@]}" up -d --no-build --wait --wait-timeout 90 api
"${compose[@]}" --profile tools run --rm --no-deps \
  --volume "$archives:/archives:ro" -e BINANCE_ARCHIVE_DIR=/archives validator \
  /app/.venv/bin/python -m pytest -q -s -p no:cacheprovider \
  tests/integration/test_history_preparation.py::test_prepared_history_normal_experiment_requests
```

The second test uses the running API's normal definition/experiment endpoints:
an incomplete range extending to April 1 must return 400; January 1 (288 bars)
and the full range must return 200 with persisted readback. The full request is
repeated with the same version and seed; inputs, metrics and ordered trades must
match while experiment IDs differ. It records timings, IDs, inputs, metrics and
hashes; it does not bypass creation via a repository. Without
`BINANCE_ARCHIVE_DIR`, these opt-in trials and the existing 90-day trace trial are
**skipped, not passed**. They do not prove packaged UI acceptance (tasks 2.x).
Retain the project, local secret-file path and output for inspection. Do not run
global Docker stop/prune/reset commands or remove any shared volume.

## Run the pinned sentiment pass (issue #63, tasks 1.2–2.3)

The operator pass is a **one-shot, separately invoked** command; it does not replace the worker's
five-minute RSS/Gemini loop and does not run on a schedule. Each invocation fetches the approved SEC
RSS feed once (10-second timeout, 2 MiB response ceiling), commits what it stored, then classifies at
most 100 pending articles with `ProsusAI/finbert` pinned to
`4556d13015211d73dccd3fdd39d39232506f3e43` and score mapping `v1`.

Prerequisites: the approved packages and the prepared read-only asset cache from
[the sentiment runtime](sentiment-runtime.md#local-asset-delivery). `make build` already builds the
isolated `sentiment` image target, which is the only image that installs `torch` and `transformers`.

```bash
make build
export SENTIMENT_MODEL_CACHE=/absolute/path/to/prepared-cache   # contains hub/models--ProsusAI--finbert/...
docker compose --profile sentiment run --rm sentiment
```

The service mounts `SENTIMENT_MODEL_CACHE` at `/models` read-only, sets `HF_HOME=/models` and
`HF_HUB_OFFLINE=1`, and connects to the project database through `DATABASE_URL`. It never downloads
weights and never writes outside PostgreSQL and `/tmp`.

The last stdout line is a bounded JSON report: `status` (`completed`, `empty`, `partial` or `failed`),
per-provider `fetched`, `stored`, `status` and `failure_category`, and classification `attempted`,
`classified`, `unclassified`, `failed` and `failure_categories`. No article text, feed URL or exception
message appears in it. The exit code is 0 only for `completed` and `empty`; `partial` and `failed`
return 1 so a feed or model outage is visible to the operator. Re-running the same command retries
whatever stayed unclassified and never stores a duplicate prediction.

| Outcome | Report evidence | Stored behaviour |
|---|---|---|
| Feed timeout, HTTP error or unreachable host | `status: partial/failed`, provider `failure_category` such as `provider_timeout`, `provider_http_status`, `provider_unreachable`, `invalid_feed` | Existing news rows and classifications are untouched; chart reads and technical backtests keep working |
| Model runtime or assets unavailable | classification `failed` equals `attempted`, `failure_categories` `["model_runtime_missing"]` or `["model_assets_unavailable"]`, `classified` 0 | Articles stay unclassified; a later pass with restored assets classifies each one once |
| Empty feed | `status: empty`, every provider `fetched` 0 with `failure_category` null | Reported honestly as zero collected items, not as an error |

Recorded acceptance evidence for the real article through the stored API reads (task 2.2) and for
feed and model outages during chart updates and a technical backtest (task 2.3) lives in
[the issue #63 runtime acceptance record](../design/review/issue63-runtime-sentiment-acceptance.md).
Run those trials only against a disposable database or the local stack, never a live deployment.

## Stop and recover

```bash
make down
make up
```

`make down` removes the Compose containers and network but preserves the named PostgreSQL volume. A code rollback should check out the desired reviewed Git revision and rebuild/restart the affected services with `make setup` and `make up`. Do not use `docker compose down --volumes` for routine recovery.

Database schema rollback is not automatic. The durable-queue migration has a downgrade that drops `search_runs`, `jobs`, and queue dispatch state, including their persisted search progress. Do not use schema downgrade for routine code rollback. Before any schema downgrade, preserve data with a reviewed backup/restore procedure and verify the rollback against a disposable database. Re-upgrade with the normal `make up` migration path and verify `/readyz` and `/metrics` before resuming local work.

### Disposable rollback rehearsal record (2026-12-19)

This rehearsal used only the uniquely named Compose project
`csl-issue13-rollback-20261219-a91f2d`, its `crypto_strategy_lab` database, and its
`csl-issue13-rollback-20261219-a91f2d_postgres-data` volume. The existing
`csl-issue13-worker-health_postgres-data` and `csl-pr2-dev_postgres-data` volumes were not targets.
No production database or existing named volume was used. Do not reuse this project name for a
future rehearsal.

This was a one-off rehearsal in the WSL verification mirror; these recorded paths identify that
isolated run and are not reusable deployment paths. Commands used:

```bash
project=csl-issue13-rollback-20261219-a91f2d
root=/home/tran-anh-khoa/opencode-work/issue13-worker-health-fbad2f4
code=/home/tran-anh-khoa/opencode-work/issue13-rollback-code-fbad2f4
compose=(docker compose --env-file "$root/.env" -p "$project" -f "$code/docker-compose.yml")
network="$root/.superpowers/worker-health/rollback-network.yml"
backup="$root/.superpowers/worker-health/rollback-before.dump"
seed="$root/.superpowers/worker-health/rollback-seed.sql"
export HOST_BIND_IP=127.0.0.15
compose+=(-f "$network")
"${compose[@]}" config --quiet
"${compose[@]}" ps -a
docker volume ls -q --filter "name=${project}_postgres-data"
```

Before starting services, `ps -a` showed no target project containers and the target volume lookup
was empty. The resolved database volume was `${project}_postgres-data`; inspection after creation
showed the database container and volume labeled with that exact Compose project. The additional
network file selected subnet `10.251.20.0/24` because Docker's default address pools were exhausted.
It was stored outside the repository's tracked files.

The database was initialized and migrated with:

```bash
"${compose[@]}" up -d db
"${compose[@]}" up -d --build migrate
"${compose[@]}" run --rm --no-deps migrate alembic -c /app/migrations/alembic.ini current
```

The Compose files and application source came from the exported baseline revision
`fbad2f4053292caea387c2e91f0de9cb0db0ca54`. The migration reported
`0010_news_sentiment (head)`. Disposable records were inserted into one
search run/job and one news/sentiment result, then a PostgreSQL custom-format backup was captured
and its table-of-contents listing checked:

```bash
"${compose[@]}" exec -T db psql -v ON_ERROR_STOP=1 -U postgres -d crypto_strategy_lab < "$seed"
"${compose[@]}" exec -T db pg_dump -U postgres -d crypto_strategy_lab -Fc > "$backup"
docker run --rm -i postgres:18.1-bookworm@sha256:cc9f4143a8d2fa8cf3749d0cb4d26ecf2d53a77a2ac807e9ebd67ae22426221a pg_restore --list < "$backup"
```

The backup was nonempty and listed `jobs`, `search_runs`, `news_items`, and `sentiment_results`.
Before downgrade, the target database identity was checked with
`"${compose[@]}" ps db` and
`"${compose[@]}" exec -T db psql -U postgres -d crypto_strategy_lab -Atqc "SELECT current_database(), (SELECT system_identifier FROM pg_control_system())"`;
the output named `crypto_strategy_lab` and system identifier `7720981917518295080`. The database
container and volume labels both named the disposable project.
The rollback and recovery sequence was:

```bash
"${compose[@]}" run --rm --no-deps migrate alembic -c /app/migrations/alembic.ini downgrade 0005_leaderboard
"${compose[@]}" exec -T db pg_restore --clean --if-exists --no-owner --exit-on-error --role=lab_migrator -U postgres -d crypto_strategy_lab < "$backup"
"${compose[@]}" run --rm --no-deps migrate alembic -c /app/migrations/alembic.ini current
"${compose[@]}" up -d --build --wait --wait-timeout 120 api worker
docker exec "${project}-api-1" python -c 'from urllib.request import urlopen; r=urlopen("http://127.0.0.1:8000/readyz", timeout=3); print(r.status, r.read().decode())'
docker exec "${project}-api-1" python -c 'from urllib.request import urlopen; r=urlopen("http://127.0.0.1:8000/metrics", timeout=3); print(r.status, r.read().decode())'
"${compose[@]}" ps
```

After restoring, the migration head was `0010_news_sentiment`; counts for the seeded job, search run,
news item, and sentiment result were each one. The API container returned `200 {"status":"ready"}`
from `/readyz`; `/metrics` returned 200 and showed one queued search job; Compose reported API and
worker healthy. WSL host-side curl to the forwarded address reset its connection, so external host
access was not counted as verified. Cleanup was scoped to this exact project. This rehearsal proves recovery only for the disposable local database; it is not production rollback approval or a substitute for a reviewed production backup/restore procedure.

Post-cleanup checks:

```bash
"${compose[@]}" down --volumes --remove-orphans
docker volume ls -q --filter "name=${project}_postgres-data"
docker volume ls -q --filter name=csl-issue13-worker-health_postgres-data
docker volume ls -q --filter name=csl-pr2-dev_postgres-data
```

## Redis Streams Result Projection & Rollback

`docker-compose.yml` runs a non-authoritative `redis:7.4-alpine` service (`--save "" --appendonly no`) for `OutboxRelay` and `StreamsProjector` (`lab:result-events`, consumer group `leaderboard-projectors`, `MAXLEN ~ 10000`). PostgreSQL remains the source of truth for committed experiments, `result_outbox`, and `context_revisions`.

- **Outage / trim recovery:** If Redis restarts or flushes, `StreamsProjector.reconcile_once()` rebuilds any stale `context_revisions` (`source_revision > projected_revision`) directly from PostgreSQL without rerunning backtests.
- **Canary cutover & rollback:** `switch_context_writer(connection, owner_id, context, "projector")` transfers visible rank writes to the projector only when `source_revision == projected_revision` and `projection_error IS NULL`. Rolling back calls `switch_context_writer(..., "sync")` after fencing projector consumers, restoring synchronous `LeaderboardRepository.refresh_context` writes while preserving all outbox history.

The disposable volume lookup was empty; both pre-existing volume names remained in the output.

## Verification

Run `make validate` for the complete local gate sequence. Operational runtime checks are part of `make integration`; use `make status`, the health endpoints, and `/metrics` to inspect a running stack. Experiment-level metrics, dashboards, and alerting are not exposed as operational telemetry. Do not interpret an unavailable metrics endpoint as zero activity.
