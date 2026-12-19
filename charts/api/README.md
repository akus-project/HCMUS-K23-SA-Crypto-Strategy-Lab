# API Helm chart

Installs one API Deployment and an internal ClusterIP Service on port 8000, both named after the release. Requires a prepared PostgreSQL database with migrations applied and an existing Secret containing the runtime `DATABASE_URL`. Database/worker provisioning and migrations are managed separately; asynchronous jobs require a worker.

From the repository root, select a source commit whose API image is published, then:

```bash
helm upgrade --install api ./charts/api \
  --namespace crypto-strategy-lab --create-namespace \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string databaseSecret.name=crypto-strategy-lab-database \
  --wait --timeout 5m
helm test api --namespace crypto-strategy-lab --logs
```

| Value | Purpose |
| --- | --- |
| `image.repository` | Defaults to `ghcr.io/akus-project/hcmus-k23-sa-crypto-strategy-lab/backend` |
| `image.tag` | Required independently selected published tag; empty by default |
| `image.pullSecrets` | Optional existing registry Secret name references |
| `databaseSecret.name` | Required existing database Secret in the release namespace |
| `databaseSecret.key` | Defaults to `DATABASE_URL` |

The API's startup/liveness probe uses `/healthz`; readiness uses `/readyz` and requires database access. Recreate upgrades maintain one active API instance and can interrupt traffic during upgrades. The container uses UID/GID 10001, a read-only root filesystem, writable `/tmp`, dropped capabilities, and no service-account token.

Use `helm status api -n crypto-strategy-lab` and `kubectl -n crypto-strategy-lab logs api-smoke` to inspect failed runtime tests. Failed test Pods remain until the next test run. Use `helm history api -n crypto-strategy-lab` and `helm rollback api -n crypto-strategy-lab` only after checking external database compatibility; chart rollback does not roll back migrations. `helm uninstall api -n crypto-strategy-lab` leaves the web release, external database, and Secrets untouched.
