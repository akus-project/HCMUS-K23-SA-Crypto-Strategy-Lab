# Tasks

## 1. VM cluster and runner

- [x] 1.1 Install k3s, kubectl, and Helm 3.21.0 on the VM and verify cluster access through a user kubeconfig at `$HOME/.kube/config`. Verify: SSH `kubectl get nodes` returns the Ready control-plane node; evidence recorded in the issue.
- [x] 1.2 Register the GitHub self-hosted runner on the VM with label `instabox-dev` as a systemd service. Verify: the runner appears online in the repository Actions runners list; evidence recorded in the issue.

## 2. VM deployment workflow

- [x] 2.1 Create `.github/workflows/deploy-vm-dev.yml` with dev-push guards, runner label selection, kubeconfig preparation, namespace and Secret creation from `VM_DEV_DB_*` secrets, ordered Helm installs, runtime smoke tests, rollout checks, and URL reporting. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to VM Dev / deploy with live VM evidence recorded in the issue.
- [x] 2.2 Add workflow unit tests in `backend/tests/unit/test_vm_deployment.py`, write `docs/operations/vm-dev-deployment.md` with provisioning and recovery commands, link it from the local runbook, and configure the `VM_DEV_DB_*` repository secrets. Verify: Analyze Code / unit and Analyze Code / docs.
