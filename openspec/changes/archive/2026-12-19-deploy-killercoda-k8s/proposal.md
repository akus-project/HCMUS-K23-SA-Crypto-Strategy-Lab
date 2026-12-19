# Proposal

## Why

The owner wants the dev Killercoda deployment to run on Kubernetes inside the sandbox, using the repository's Helm charts, instead of Docker Compose. The charts exist but only cover the api and web components; PostgreSQL, migrations, and the worker have no Kubernetes packaging yet.

## What Changes

- Add a new `killercoda-k8s-deployment` capability: the dev sandbox runs a single-node Kubernetes cluster (k3s) and the full application stack is installed there with Helm after each successful Analyze Code main push.
- Add `charts/postgres` for the database, its Service, persistent storage, and role initialization, reusing the pinned PostgreSQL image and init script from the Compose setup.
- Extend `charts/api` with the database migration Job and the worker Deployment, reusing the backend runtime image.
- Extend `charts/web` with node-port exposure so the app is reachable through the Killercoda dashboard.
- **BREAKING** Replace the Compose-based dev deployment: rewrite `deploy-killercoda-dev.yml` to install the stack with Helm and remove the Compose overlay from the deployment path. The base `docker-compose.yml` remains for local development.

## Capabilities

### New Capabilities

- `killercoda-k8s-deployment`: install and verify the complete stack (PostgreSQL, migrations, api, worker, web) with Helm inside the dev Killercoda sandbox.

### Modified Capabilities

None in `openspec/specs/` yet. This change supersedes the Compose-based behavior recorded in the active `publish-runtime-images` change; that reconciliation is recorded as an open question in the design.

## Impact

Changes CI deployment workflows, Helm charts, and operations documentation. No application code, dependencies, or Azure infrastructure changes. Verification: `Analyze Code / unit`, `Analyze Code / docs`, `Analyze Code / build`, and a live `Deploy to Killercoda dev / deploy` run with sandbox readiness evidence.

## Reconciliation (2026-12-19)

Implementation was merged in PR #47. The k3s sandbox deployment was removed by #48/#49 without live sandbox evidence and is superseded by deploy-azure-aks (#48); its delta spec was dropped at archive on 2026-12-19.
