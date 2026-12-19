# Proposal

## Why

The dev deployment currently targets a temporary Killercoda sandbox through a self-hosted runner. The owner wants the application deployed to Azure Kubernetes Service (AKS) from GitHub-hosted runners and wants Killercoda removed entirely. The owner then asked to make `dev` the default branch and the automatic deployment environment, with a dedicated Kubernetes namespace per environment and GitHub Environments for credential scoping, and to prepare manual staging and prod deployments.

## What Changes

- Add an `azure-aks-deployment` capability: after each successful Analyze Code dev push, a GitHub-hosted workflow authenticates to Azure, fetches AKS credentials, and installs the full stack (PostgreSQL, role bootstrap, migrations, api, worker, web) with Helm into namespace `crypto-strategy-lab-dev`.
- **BREAKING** Remove the Killercoda deployment: delete `deploy-killercoda-dev.yml`, its operations documentation, the custom runner label configuration, and Killercoda-specific references in charts and runbooks. Replace `KILLERCODA_DEV_*` repository secrets with Azure-deployment secrets.
- Expose the web tier through an Azure LoadBalancer instead of the Killercoda node port; the web chart's node-port value is replaced by a service-type value.
- Make `dev` the repository default branch; extend Analyze Code push triggers and image publication guards to `main` and `dev` so dev revisions have published images.
- Select the target through GitHub Environments `dev`, `staging`, and `prod`, each with its own namespace (`crypto-strategy-lab-<env>`), secrets, and variables; staging and prod deploy only through manual workflow dispatch with an environment and revision input.

## Capabilities

### New Capabilities

- `azure-aks-deployment`: deploy and verify the complete stack with Helm on AKS from GitHub Actions, automatically for dev and manually for staging and prod.

### Modified Capabilities

None in `openspec/specs/` yet. This change supersedes the Killercoda-based behavior recorded in the active `publish-runtime-images` and `deploy-killercoda-k8s` changes; reconciliation is recorded as an open question in the design.

## Impact

Changes CI deployment and image-publication workflows, the web chart Service, documentation, the repository default branch, GitHub Environments, and repository secrets. No application code or new dependencies. Verification: `Analyze Code` checks and a live AKS deployment, which requires an existing AKS cluster and Azure credentials configured as environment or repository secrets.
