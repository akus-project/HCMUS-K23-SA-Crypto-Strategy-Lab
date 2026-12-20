# Design

## Context

The owner wants a temporary dev deployment target while Azure AKS is not yet provisioned. An InstaBox VM (Debian 13, 4 vCPU, 8 GiB RAM) is available with SSH access. The VM now runs a single-node k3s cluster (v1.37.4+k3s1) with kubectl and Helm 3.21.0 installed, and a GitHub self-hosted runner registered with the `instabox-dev` label as a systemd service. The Azure deployment change (`deploy-azure-aks`) remains active and unchanged.

## Goals / Non-Goals

**Goals:**

- Deploy the full stack with Helm onto the VM's k3s cluster after each successful dev analysis, using the VM's self-hosted runner.
- Reuse the existing charts and the Azure workflow's namespace/Secret creation and ordered install pattern.
- Document VM provisioning and recovery so the temporary environment can be rebuilt.

**Non-Goals:**

- Changes to the Azure workflow or AKS provisioning; staging/production environments; local Compose development; application code changes; new dependencies.

## Reuse inventory

- `charts/postgres`, `charts/api`, `charts/web`: all workloads, hooks, values schemas, smoke tests, and render tests.
- `.github/workflows/deploy-azure.yml`: trigger guards, namespace/Secret/ConfigMap creation, ordered Helm installs, `helm test`, rollout checks, and URL reporting pattern.
- `docker/postgres/init/10-create-app-role.sh` and the pinned PostgreSQL image.
- `backend/tests/unit/test_azure_deployment.py`: workflow regression test pattern.

## Decisions

### D1: Single-node k3s on the existing VM with a labeled self-hosted runner

Use the installed k3s and register the runner with label `instabox-dev` as a systemd service so it starts on boot. The k3s `kubectl` wrapper defaults to the root-only `/etc/rancher/k3s/k3s.yaml`; the workflow copies that kubeconfig to the runner user's `$HOME/.kube/config` and exports `KUBECONFIG` there. Rejected: kind/k3d (container-oriented CI tools) and running the runner in the foreground (no auto-restart).

### D2: Reuse the dev namespace and separate VM database secrets

Deploy into namespace `crypto-strategy-lab-dev` on the VM cluster, with the same Kubernetes Secret and ConfigMap names as the Azure workflow. Database credentials come from new `VM_DEV_DB_ADMIN_PASSWORD`, `VM_DEV_DB_PASSWORD`, and `VM_DEV_DB_MIGRATION_PASSWORD` repository secrets so the VM and Azure credentials stay independent.

### D3: Same ordered deployment sequence as Azure

Create the namespace, Secrets, init ConfigMap, and GHCR registry Secret, then install `postgres`, `api`, and `web` with `helm upgrade --install --wait` in order, run `helm test` for all three releases, check Deployment rollouts, and report the web URL. The web chart's default `service.type: LoadBalancer` is used; k3s's servicelb component provides the address.

### D4: Temporary VM lifecycle caveats

The InstaBox VM can pause when idle, which takes the runner offline; the owner resumes the VM from the dashboard to run a deployment. k3s local-path volume data persists across redeployments while the VM exists but is lost if the VM is deleted. The VM is a test target, not a production environment.

## New files and surface

- `.github/workflows/deploy-vm-dev.yml`.
- `backend/tests/unit/test_vm_deployment.py`.
- `docs/operations/vm-dev-deployment.md` and a link from the local runbook.
- `VM_DEV_DB_*` repository secrets (values never committed).

## Open questions

- Whether the VM's pause behavior requires a keepalive or manual resume for unattended deployments.
- How the web LoadBalancer address is reached from the owner's machine (InstaBox port publishing or port-forward).

## Live verification note (2026-12-20)

The first live deployment exposed a PostgreSQL 18 image requirement: the data PVC must be mounted at `/var/lib/postgresql` rather than `/var/lib/postgresql/data`, so the image can use its major-version-specific data directory. The chart's volume mount was corrected and validated on the VM with a fresh namespace (postgres-0 Running).

## Live verification note (2026-12-20)

Helm test hook pods are deleted after success, so `helm test --logs` failed after a successful test; both deployment workflows now run `helm test` without `--logs`. The web Service listens on port 4173, so the URL check and report use the Service's actual port instead of assuming port 80. Both fixes were validated on the VM: all three smoke tests report Succeeded and HTTP 200 returns through the LoadBalancer address on port 4173.
