# Local operations runbook

This runbook covers the local Docker Compose scaffold. It does not define Azure deployment or production rollback; the Azure topology and deployment controls remain approval-gated.

For the Azure deployment workflow, see [Azure deployment](azure-deployment.md).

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

`/metrics` currently exposes the measured PostgreSQL queue/job signals above. Candle ingestion,
reconnect and gap measurements, experiment duration, news/sentiment outcomes, and WebSocket-client
counts are deferred until ownership, labels, and a storage/exposition boundary are separately
approved; do not interpret them as measured zeroes.

Runtime sentiment inference is also deferred. No production caller invokes the sentiment service
or analyzer. Reconsider packaging only with an approved production classification caller, model
license, pinned runtime, and model artifact/footprint proposal. This local stack does not claim to
classify news.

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

The disposable volume lookup was empty; both pre-existing volume names remained in the output.

## Verification

Run `make validate` for the complete local gate sequence. Operational runtime checks are part of `make integration`; use `make status`, the health endpoints, and `/metrics` to inspect a running stack. Experiment-level metrics, dashboards, and alerting are not exposed as operational telemetry. Do not interpret an unavailable metrics endpoint as zero activity.
