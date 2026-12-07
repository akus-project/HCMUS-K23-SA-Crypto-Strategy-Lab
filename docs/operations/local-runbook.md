# Local operations runbook

This runbook covers the local Docker Compose scaffold. It does not define Azure deployment or production rollback; the Azure topology and deployment controls remain approval-gated.

## Start and inspect

From Ubuntu/WSL at the repository root:

```bash
make setup
make up
make status
curl -fsS http://127.0.0.1:8000/healthz
curl -fsS http://127.0.0.1:8000/readyz
```

`/healthz` reports API process liveness. `/readyz` reports PostgreSQL readiness and is the API Compose health check. The worker Compose health check runs its database connectivity probe. Inspect detailed service output with `docker compose logs --follow api worker db`.

API request logs are JSON lines on standard output. They include a bounded request ID, method, route template, status code, and duration; query strings and request bodies are excluded. A valid `X-Request-ID` containing 1–64 ASCII letters, digits, `.`, `_`, or `-` is retained and returned. Invalid or missing values are replaced with a generated UUID. Job and experiment context fields are reserved for the corresponding handlers and remain null until those capabilities provide them.

## Stop and recover

```bash
make down
make up
```

`make down` removes the Compose containers and network but preserves the named PostgreSQL volume. A code rollback should check out the desired reviewed Git revision and rebuild/restart the affected services with `make setup` and `make up`. Do not use `docker compose down --volumes` for routine recovery.

Database schema rollback is not automatic. Before applying any future non-empty migration, its owner must document a compatible forward fix or a reviewed backup/restore procedure. The current scaffold migration is empty, so there is no application schema to downgrade.

## Verification

Run `make validate` for the complete local gate sequence. Operational runtime checks are part of `make integration`; use `make status` and the health endpoints to inspect a running stack. Queue depth, job duration/failure metrics, experiment metrics, dashboards, and alerting are not implemented because the durable queue and business handlers are not present. Do not interpret absent metrics as zero activity.
