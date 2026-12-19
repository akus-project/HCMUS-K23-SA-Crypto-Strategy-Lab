# Design

## Context

The dev deployment currently installs the full stack with Helm into k3s on a Killercoda sandbox through a self-hosted runner (see `deploy-killercoda-k8s`). The owner wants deployment on AKS from GitHub-hosted runners and wants Killercoda removed. AKS and Azure credentials do not exist yet and are prerequisites, not deliverables of this change.

## Goals / Non-Goals

**Goals:**

- Deploy the full stack with Helm onto an existing AKS cluster after each successful main analysis, using GitHub-hosted runners.
- Remove Killercoda deployment files, configuration, secrets, and documentation.

**Non-Goals:**

- Provisioning AKS or Azure networking through code; local development Compose workflow; staging/production environment promotion; application code changes; new dependencies.

## Reuse inventory

- `charts/postgres`, `charts/api`, `charts/web`: all workloads, hooks, values schemas, smoke tests, and render tests at `charts/tests/test_charts.py`.
- `.github/workflows/deploy-killercoda-dev.yml`: trigger, guards, concurrency, namespace/Secret/ConfigMap creation, and ordered Helm installs to reuse.
- `docker/postgres/init/10-create-app-role.sh` and the pinned PostgreSQL image.
- `docs/operations/killercoda-dev-deployment.md`: structure to replace with Azure setup and recovery instructions.

## Decisions

### D1: GitHub-hosted runner with Azure CLI

Use `ubuntu-latest`; install Azure CLI, Helm, and kubectl on the runner and authenticate with a service principal stored as repository secrets `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID`. Rejected: workload identity federation (no long-lived secret, but requires additional Azure and repository federation setup); it remains a future alternative.

### D2: AKS credentials per deployment

Run `az aks get-credentials` for the configured resource group and cluster so each deployment targets the analyzed revision's images on the intended cluster. Cluster name and resource group are repository variables or workflow constants recorded in the operations documentation.

### D3: Reuse the existing deployment sequence

Create the namespace, database Secrets, init ConfigMap, and GHCR registry Secret exactly as the Killercoda workflow did, then install `postgres`, `api`, and `web` with `helm upgrade --install --wait` in order, run `helm test`, and check rollouts. Database repository secrets are renamed to `AZURE_DB_ADMIN_PASSWORD`, `AZURE_DB_PASSWORD`, and `AZURE_DB_MIGRATION_PASSWORD`; the old `KILLERCODA_DEV_*` secrets are removed.

### D4: LoadBalancer web exposure

Replace the Killercoda-specific web `nodePort` value with a `service.type` value (default `LoadBalancer`; `ClusterIP` for internal-only). The workflow relies on the default and reports the LoadBalancer public URL. API and PostgreSQL remain internal Services.

### D5: Killercoda removal

Delete `.github/workflows/deploy-killercoda-dev.yml`, `docs/operations/killercoda-dev-deployment.md`, and `.github/actionlint.yaml` (its custom label existed only for the Killercoda runner). Remove the Killercoda link from `docs/operations/local-runbook.md` and Killercoda references from chart READMEs. Delete the `KILLERCODA_DEV_*` repository secrets after the Azure deployment secrets are configured.

## New files and surface

- `.github/workflows/deploy-azure.yml`.
- `charts/web` service type value plus schema and render-test updates.
- New Azure operations documentation; deletion of Killercoda documentation.

## Open questions

- Azure subscription, resource group, region, and AKS cluster name; the owner must provide or create them.
- Service principal versus workload identity federation for Azure authentication.
- When `publish-runtime-images` and `deploy-killercoda-k8s` are archived, reconcile their Killercoda specs with this replacement.
