# API Helm chart

Installs one API Deployment, one worker Deployment, one migration Job, and an internal ClusterIP Service, all named after the release. Requires a prepared PostgreSQL database with migrations applied and existing Secrets containing the runtime and migrator `DATABASE_URL` values. Database provisioning is managed separately; the migration Job and worker run as part of this chart.

From the repository root, select a source commit whose API image is published, then:

```bash
helm upgrade --install api ./charts/api \
  --namespace crypto-strategy-lab --create-namespace \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string databaseSecret.name=crypto-strategy-lab-database \
  --set-string migrationDatabaseSecret.name=crypto-strategy-lab-migrator \
  --wait --timeout 5m
helm test api --namespace crypto-strategy-lab --logs
```

The migration Job is a `pre-install,pre-upgrade` hook: Helm runs `alembic upgrade head` with the migrator `DATABASE_URL` and waits for it to complete before creating or updating the API and worker Deployments. The worker runs `python -m lab.worker` with the app `DATABASE_URL`.

| Value | Purpose |
| --- | --- |
| `image.repository` | Defaults to `ghcr.io/akus-project/hcmus-k23-sa-crypto-strategy-lab/backend` |
| `image.tag` | Required independently selected published tag; empty by default |
| `image.pullSecrets` | Optional existing registry Secret name references |
| `databaseSecret.name` | Required existing Secret for the app and worker `DATABASE_URL` |
| `databaseSecret.key` | Defaults to `DATABASE_URL` |
| `migrationDatabaseSecret.name` | Required existing Secret for the migration `DATABASE_URL` |
| `migrationDatabaseSecret.key` | Defaults to `DATABASE_URL` |

The API's startup/liveness probe uses `/healthz`; readiness uses `/readyz` and requires database access. Recreate upgrades maintain one active API instance and can interrupt traffic during upgrades. Containers use UID/GID 10001, a read-only root filesystem, writable `/tmp`, dropped capabilities, and no service-account token.

Use `helm status api -n crypto-strategy-lab` and `kubectl -n crypto-strategy-lab logs api-smoke` to inspect failed runtime tests. Failed test Pods remain until the next test run. Use `helm history api -n crypto-strategy-lab` and `helm rollback api -n crypto-strategy-lab` only after checking external database compatibility; chart rollback does not roll back migrations. `helm uninstall api -n crypto-strategy-lab` leaves the web and PostgreSQL releases, external data, and Secrets untouched.
