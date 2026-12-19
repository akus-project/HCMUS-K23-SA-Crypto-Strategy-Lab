# PostgreSQL Helm chart

Installs one PostgreSQL StatefulSet with a persistent volume claim and a headless Service, both named after the release, plus a bootstrap Job and a runtime smoke test. Requires an existing Secret with `POSTGRES_PASSWORD`, `DB_PASSWORD`, and `DB_MIGRATION_PASSWORD` keys and an existing ConfigMap containing `10-create-app-role.sh`; the dev deployment workflow creates both from repository inputs.

From the repository root, with the prerequisites created:

```bash
helm upgrade --install postgres ./charts/postgres \
  --namespace crypto-strategy-lab \
  --set-string auth.secretName=crypto-strategy-lab-postgres \
  --set-string init.configMapName=crypto-strategy-lab-init \
  --wait --timeout 5m
helm test postgres --namespace crypto-strategy-lab --logs
```

| Value | Purpose |
| --- | --- |
| `image.repository` | Defaults to `docker.io/library/postgres` |
| `image.tag` | Defaults to `18.1-bookworm` |
| `image.digest` | Defaults to the Compose-pinned digest |
| `image.pullSecrets` | Optional existing registry Secret name references |
| `auth.database` | Defaults to `crypto_strategy_lab` |
| `auth.user` | Defaults to `postgres` |
| `auth.secretName` | Required existing Secret with `POSTGRES_PASSWORD`, `DB_PASSWORD`, and `DB_MIGRATION_PASSWORD` keys |
| `init.configMapName` | Required existing ConfigMap containing `10-create-app-role.sh` |
| `storage.size` | Defaults to `1Gi` |

The StatefulSet mounts the init script into `/docker-entrypoint-initdb.d` for first initialization. The bootstrap Job is a `post-install,post-upgrade` hook: it waits for `pg_isready` and runs the same script on every install and upgrade so role passwords match current Secrets. Helm waits for the hook to complete before the next release is installed.

Database data persists in the PVC across redeployments in the same cluster and is lost if the cluster is recreated.
