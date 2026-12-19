# Design

## Context

The dev Killercoda deployment currently uses Docker Compose on a self-hosted runner inside the sandbox (see `publish-runtime-images`). The owner wants the same sandbox to run Kubernetes instead, deployed with the repository's Helm charts, with PostgreSQL, migrations, and the worker included. The sandbox is a temporary Ubuntu VM; the self-hosted runner already lives there.

## Goals / Non-Goals

**Goals:**

- Deploy the full stack (PostgreSQL, role bootstrap, migrations, api, worker, web) with Helm into k3s on the dev sandbox after each successful main analysis.
- Reuse the existing charts, images, init script, and workflow guards.

**Non-Goals:**

- Local development Compose workflow, Azure/AKS, staging/production environments, application code changes, and new third-party dependencies.

## Reuse inventory

- `charts/api`, `charts/web`: Deployments, Services, smoke-test hooks, values schemas, and shared render tests at `charts/tests/test_charts.py`.
- `docker-compose.yml`: pinned `postgres:18.1-bookworm` image, database/role names, and the api/worker/migrate commands.
- `docker/postgres/init/10-create-app-role.sh`: idempotent role and grant initialization.
- `backend/Dockerfile` runtime image: `alembic -c /app/migrations/alembic.ini upgrade head` for migrations and `python -m lab.worker` for the worker.
- `.github/workflows/deploy-killercoda-dev.yml`: `workflow_run` trigger, success/push/main/same-repository guards, concurrency serialization, and SHA checkout.
- `docs/operations/killercoda-dev-deployment.md`: runner registration and recovery structure to extend.

## Decisions

### D1: k3s single node in the existing dev sandbox

Install k3s in the dev sandbox; the self-hosted runner uses its kubeconfig at `/etc/rancher/k3s/k3s.yaml` and needs `kubectl` and `helm` available. Rejected: kind (designed for CI containers, heavier orchestration for a long-running sandbox) and k3d (same container-oriented model). Trade-off: the sandbox must be re-provisioned after expiry, which matches the existing temporary-sandbox caveat.

### D2: PostgreSQL as plain manifests in a new `charts/postgres`

StatefulSet with a PVC, a headless Service, and a ConfigMap carrying `10-create-app-role.sh`, using the same pinned PostgreSQL image as Compose. Rejected: a third-party PostgreSQL Helm chart (adds an external dependency and values surface the repo does not otherwise use). Implementation: the workflow creates the ConfigMap from `docker/postgres/init/10-create-app-role.sh` at deploy time and the chart references it through `init.configMapName`, keeping a single source for the script.

### D3: Bootstrap and migrations as Jobs; worker in `charts/api`

A bootstrap Job runs the existing init script after PostgreSQL readiness, replacing the Compose `db-bootstrap` service. The migration Job in `charts/api` runs `alembic upgrade head` with the migrator `DATABASE_URL`, replacing Compose `migrate`. A worker Deployment in `charts/api` runs `python -m lab.worker` with the app `DATABASE_URL`, replacing Compose `worker`. Ordering uses Helm hooks rather than plain Jobs: the bootstrap Job is a `post-install,post-upgrade` hook in `charts/postgres` and the migration Job is a `pre-install,pre-upgrade` hook in `charts/api`. Helm waits for hook completion between the three install commands, replacing Compose `depends_on` conditions. Plain Job resources were rejected because API and worker Pods could start before migrations finish.

### D4: Secrets created at deploy time

The workflow creates the namespace plus Secrets from repository secrets: PostgreSQL admin credentials, the app `DATABASE_URL` Secret consumed through the existing `databaseSecret` value, a migrator `DATABASE_URL` Secret for the migration Job, and a GHCR docker-registry Secret consumed through the existing `image.pullSecrets` value. No credential value enters Helm values or manifests.

### D5: Web node port for dashboard access

`charts/web` gains an optional node port (default `30473`; `nodePort=0` renders ClusterIP) so the Killercoda dashboard can reach the web tier on the sandbox VM. The api remains ClusterIP and web proxies to `apiOrigin=http://api:8000` in the same namespace. Rejected: a background `kubectl port-forward` (process lifetime tied to the job).

### D6: Workflow replacement

`deploy-killercoda-dev.yml` keeps its trigger, guards, concurrency group, and SHA checkout, then verifies cluster access, creates namespace/Secrets/ConfigMap, installs `postgres`, `api`, and `web` with `helm upgrade --install --wait` in order, runs `helm test` for all three releases, checks rollouts and the web node port, and reports the dashboard URL. `.github/deploy/killercoda-dev.compose.yml` is deleted; base `docker-compose.yml` stays for local development. The previous Docker login and isolated Docker configuration steps are removed; registry authentication moves into the namespace docker-registry Secret.

### D7: Persistence caveat

Database data lives in the k3s local-path volume on the sandbox VM and is retained across redeployments in the same sandbox, but is lost when the sandbox expires — the same limitation as the previous Compose volume.

## New files and surface

- `charts/postgres/`: Chart.yaml, values + schema, templates (StatefulSet, Service, ConfigMap, PVC), README.
- `charts/api/templates/migrate.yaml`, `charts/api/templates/worker.yaml` plus values/schema additions.
- `charts/web` node-port value plus schema addition.
- Render-test additions in `charts/tests/test_charts.py`; workflow rewrite; documentation updates.

## Open questions

- Exact k3s install command and version pinning for the sandbox; record verified commands in the operations doc during implementation.
- GHCR package visibility determines whether the registry pull Secret is required in the namespace.
- Confirm node port `30473` is acceptable to the owner.
- When `publish-runtime-images` is archived, reconcile its `killercoda-deployment` spec with this replacement.

## Reconciliation (2026-12-19)

The charts and workflow were merged in PR #47 with passing Analyze Code / unit, / build, and / docs checks. The k3s sandbox deployment and its operations guide were later removed by #48/#49 without a successful live sandbox run, and the web nodePort was replaced by service.type LoadBalancer in #49. At the owner's request, tasks 2.1 and 2.2 are recorded as superseded by deploy-azure-aks (#48). The killercoda-k8s-deployment delta spec was dropped because its deployment behavior no longer exists; deployment is now specified by azure-aks-deployment (#48). The change was archived on 2026-12-19.
