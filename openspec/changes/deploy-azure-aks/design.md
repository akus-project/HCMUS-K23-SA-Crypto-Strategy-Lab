# Design

## Context

The dev deployment currently installs the full stack with Helm into k3s on a Killercoda sandbox through a self-hosted runner (see `deploy-killercoda-k8s`). The owner wants deployment on AKS from GitHub-hosted runners and wants Killercoda removed. AKS and Azure credentials do not exist yet and are prerequisites, not deliverables of this change. The owner then requested `dev` as the default branch and automatic deployment environment, a dedicated Kubernetes namespace per environment, GitHub Environments for credential scoping, and preparation of manual staging and prod deployments.

## Goals / Non-Goals

**Goals:**

- Deploy the full stack with Helm onto an existing AKS cluster after each successful dev analysis, using GitHub-hosted runners, and prepare manual staging and prod deployments.
- Remove Killercoda deployment files, configuration, secrets, and documentation.
- Scope credentials and cluster targets per environment through GitHub Environments and per-environment namespaces.

**Non-Goals:**

- Provisioning AKS or Azure networking through code; local development Compose workflow; staging/production AKS provisioning; application code changes; new dependencies.

## Reuse inventory

- `charts/postgres`, `charts/api`, `charts/web`: all workloads, hooks, values schemas, smoke tests, and render tests at `charts/tests/test_charts.py`.
- `.github/workflows/deploy-killercoda-dev.yml`: trigger, guards, concurrency, namespace/Secret/ConfigMap creation, and ordered Helm installs to reuse.
- `.github/workflows/analyze-code.yml` and `.github/workflows/build-publish-images.yml`: push triggers and publication guards to extend to `dev` so dev revisions have published images.
- `docker/postgres/init/10-create-app-role.sh` and the pinned PostgreSQL image.
- `docs/operations/killercoda-dev-deployment.md`: structure to replace with Azure setup and recovery instructions.

## Decisions

### D1: GitHub-hosted runner with Azure CLI

Use `ubuntu-latest`; install Azure CLI, Helm, and kubectl on the runner and authenticate with a service principal stored as GitHub Environment secrets `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`, and `AZURE_SUBSCRIPTION_ID`, with repository secrets as fallback. Rejected: workload identity federation (no long-lived secret, but requires additional Azure and repository federation setup); it remains a future alternative.

### D2: AKS credentials per deployment

Run `az aks get-credentials` for the configured resource group and cluster so each deployment targets the selected revision's images on the intended cluster. Cluster name and resource group are environment variables (repository variables as fallback) recorded in the operations documentation.

### D3: Reuse the existing deployment sequence

Create the namespace, database Secrets, init ConfigMap, and GHCR registry Secret exactly as the Killercoda workflow did, then install `postgres`, `api`, and `web` with `helm upgrade --install --wait` in order, run `helm test`, and check rollouts. Database repository secrets are renamed to `AZURE_DB_ADMIN_PASSWORD`, `AZURE_DB_PASSWORD`, and `AZURE_DB_MIGRATION_PASSWORD`; the old `KILLERCODA_DEV_*` secrets are removed.

### D4: LoadBalancer web exposure

Replace the Killercoda-specific web `nodePort` value with a `service.type` value (default `LoadBalancer`; `ClusterIP` for internal-only). The workflow relies on the default and reports the LoadBalancer public URL. API and PostgreSQL remain internal Services.

### D5: Killercoda removal

Delete `.github/workflows/deploy-killercoda-dev.yml`, `docs/operations/killercoda-dev-deployment.md`, and `.github/actionlint.yaml` (its custom label existed only for the Killercoda runner). Remove the Killercoda link from `docs/operations/local-runbook.md` and Killercoda references from chart READMEs. Delete the `KILLERCODA_DEV_*` repository secrets after the Azure deployment secrets are configured.

### D6: dev as default branch and automatic environment

Switch the repository default branch from `main` to `dev`, extend the Analyze Code push triggers and the image publication guards in `analyze-code.yml` and `build-publish-images.yml` to `main` and `dev`, and rename the deployment workflow to `Deploy to Azure Dev`. Automatic deployment follows only successful same-repository dev push analyses and targets namespace `crypto-strategy-lab-dev`. Rejected: deploying dev from main-push analyses (dev revisions would lack published images).

### D7: GitHub Environments with per-environment namespaces

Create GitHub Environments `dev`, `staging`, and `prod`; the deploy job selects one through `environment:` and derives its namespace as `crypto-strategy-lab-<env>`. Secrets and variables resolve from the selected environment first and fall back to repository-level values with the same names. Rejected: flat per-environment secret prefixes such as `AZURE_DEV_DB_PASSWORD` (the owner chose environment scoping).

### D8: One workflow with manual dispatch for staging and prod

Keep a single workflow file. `workflow_dispatch` inputs select the target environment (choice `dev`, `staging`, `prod`) and the revision to deploy (default `dev`); staging and prod have no push trigger. The deployment SHA is resolved from the checked-out revision, and the concurrency group is serialized per environment. Rejected: separate workflow files per environment (duplicated deployment logic).

## New files and surface

- `.github/workflows/deploy-azure.yml`.
- `charts/web` service type value plus schema and render-test updates.
- New Azure operations documentation; deletion of Killercoda documentation.
- Analyze Code and Build and publish images trigger and guard updates; GitHub Environments `dev`, `staging`, and `prod`; repository default branch switched to `dev`.

## Open questions

- Azure subscription, resource group, region, and AKS cluster names per environment; the owner must provide or create them.
- Service principal versus workload identity federation for Azure authentication.
- `main` now trails `dev`; fast-forwarding `main` or deploying prod from an explicit revision is an owner decision.
- When `publish-runtime-images` and `deploy-killercoda-k8s` are archived, reconcile their Killercoda specs with this replacement.

## Live verification note (2026-12-20)

While validating the VM deployment, the same two workflow issues were found and fixed here as well: `helm test --logs` fails after successful tests because hook pods are deleted, and the web URL check must use the Service's actual port (4173) rather than port 80.
