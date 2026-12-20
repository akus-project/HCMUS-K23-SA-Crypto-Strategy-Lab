# Proposal

## Why

The Azure AKS deployment target is not available yet because Azure credentials and a cluster do not exist. The owner wants to test the same Helm-based deployment on a temporary VM (an InstaBox machine) while keeping the Azure workflow in place for later.

## What Changes

- Add a `vm-dev-deployment` capability: after each successful Analyze Code dev push, a self-hosted runner on the VM installs the full stack (PostgreSQL, role bootstrap, migrations, api, worker, web) with Helm into k3s namespace `crypto-strategy-lab-dev`.
- Add `.github/workflows/deploy-vm-dev.yml` (`Deploy to VM Dev`) running on the VM's `instabox-dev` self-hosted runner label, reusing the existing charts, namespace/Secret creation pattern, and ordered installs from the Azure workflow.
- Provision the VM with k3s, kubectl, helm, and the runner as a systemd service; document setup and recovery in `docs/operations/vm-dev-deployment.md`.
- Use separate `VM_DEV_DB_*` repository secrets for the VM database credentials.

## Capabilities

### New Capabilities

- `vm-dev-deployment`: deploy and verify the complete stack with Helm on a single-node k3s cluster on the dev VM from GitHub Actions.

### Modified Capabilities

None in `openspec/specs/` yet. The Azure AKS deployment remains a separate active change (`deploy-azure-aks`).

## Impact

Adds one deployment workflow, its unit tests, VM provisioning, and operations documentation. No application code, chart, or Azure workflow changes. Verification: `Analyze Code` checks and a live `Deploy to VM Dev` run on the VM.
