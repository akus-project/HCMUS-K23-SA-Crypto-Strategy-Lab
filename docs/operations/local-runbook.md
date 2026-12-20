# Local operations runbook

This runbook covers the local Docker Compose scaffold. It does not define Azure deployment or production rollback; the Azure topology and deployment controls remain approval-gated.

For the Azure deployment workflow, see [Azure deployment](azure-deployment.md).

For the temporary VM dev deployment on the InstaBox k3s cluster, see [VM dev deployment](vm-dev-deployment.md).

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

`/healthz` reports API process liveness. `/readyz` reports PostgreSQL readiness and is the API Compose health check. The worker Compose health check runs its database connectivity probe. Inspect detailed service output with `docker compose logs --follow api worker db`.

API request logs are JSON lines on standard output. They include a bounded request ID, method, route template, status code, and duration; query strings and request bodies are excluded. A valid `X-Request-ID` containing 1-64 ASCII letters, digits, `.`, `_`, or `-` is retained and returned. Invalid or missing values are replaced with a generated UUID. Worker job logs include the job ID; completed candidate experiment logs include the job and experiment IDs.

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

## Stop and recover

```bash
make down
make up
```

`make down` removes the Compose containers and network but preserves the named PostgreSQL volume. A code rollback should check out the desired reviewed Git revision and rebuild/restart the affected services with `make setup` and `make up`. Do not use `docker compose down --volumes` for routine recovery.

Database schema rollback is not automatic. The durable-queue migration has a downgrade that drops `search_runs`, `jobs`, and queue dispatch state, including their persisted search progress. Do not use schema downgrade for routine code rollback. Before any schema downgrade, preserve data with a reviewed backup/restore procedure and verify the rollback against a disposable database. Re-upgrade with the normal `make up` migration path and verify `/readyz` and `/metrics` before resuming local work.

## Verification

Run `make validate` for the complete local gate sequence. Operational runtime checks are part of `make integration`; use `make status`, the health endpoints, and `/metrics` to inspect a running stack. Experiment-level metrics, dashboards, and alerting are not exposed as operational telemetry. Do not interpret an unavailable metrics endpoint as zero activity.
