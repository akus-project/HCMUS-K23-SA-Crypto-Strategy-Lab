# VM dev deployment

`Deploy to VM Dev` installs the full stack with Helm onto the single-node k3s cluster on the temporary InstaBox VM. It runs after each successful `Analyze Code` dev push on the VM's self-hosted runner (label `instabox-dev`) and is independent of the Azure deployment workflow. The VM is a test target: it can pause when idle, and its data is lost if the VM is deleted.

## Prerequisites

The VM is provisioned once with SSH access (see the InstaBox dashboard **Connect** section):

1. Install k3s, which provides kubectl:

   ```bash
   curl -sfL https://get.k3s.io -o /tmp/k3s-install.sh
   sudo sh /tmp/k3s-install.sh
   sudo kubectl get nodes
   ```

2. Install Helm 3.21.0:

   ```bash
   curl -fsSL https://get.helm.sh/helm-v3.21.0-linux-amd64.tar.gz -o /tmp/helm.tgz
   tar -xzf /tmp/helm.tgz -C /tmp
   sudo install /tmp/linux-amd64/helm /usr/local/bin/helm
   ```

3. Give the runner user a kubeconfig. The k3s `kubectl` wrapper defaults to the root-only `/etc/rancher/k3s/k3s.yaml`, so copy it:

   ```bash
   mkdir -p "$HOME/.kube"
   sudo cp /etc/rancher/k3s/k3s.yaml "$HOME/.kube/config"
   sudo chown "$USER:$USER" "$HOME/.kube/config"
   export KUBECONFIG="$HOME/.kube/config"
   kubectl get nodes
   ```

   The workflow repeats this copy when the file is missing and exports `KUBECONFIG` for its steps.
4. Register the GitHub self-hosted runner as a systemd service. Create a registration token from the repository's **Settings → Actions → Runners** page, then on the VM:

   ```bash
   mkdir -p "$HOME/actions-runner" && cd "$HOME/actions-runner"
   curl -fsSL https://github.com/actions/runner/releases/download/v2.339.1/actions-runner-linux-x64-2.339.1.tar.gz -o /tmp/runner.tgz
   tar -xzf /tmp/runner.tgz
   ./config.sh --unattended --url https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab \
     --token <registration-token> --name instabox-k8s-learning --labels instabox-dev --work _work
   sudo ./svc.sh install
   sudo ./svc.sh start
   ```

   The runner appears online in the repository's Actions runners list with labels `self-hosted`, `Linux`, `X64`, and `instabox-dev`.
5. Configure repository secrets `VM_DEV_DB_ADMIN_PASSWORD`, `VM_DEV_DB_PASSWORD`, and `VM_DEV_DB_MIGRATION_PASSWORD` with separate VM-only values, generated with `openssl rand -hex 32`. The workflow fails before making changes when a required secret is missing.

## Deployment and access

The job checks out the analyzed SHA, prepares the kubeconfig, creates the `crypto-strategy-lab-dev` namespace and its Secrets and ConfigMap, then installs `postgres`, `api`, and `web` with `helm upgrade --install --wait` in that order. Helm hooks run role bootstrap after the PostgreSQL install and migrations before the API and worker start. The job runs `helm test` for all three releases, checks Deployment rollouts, and reports the web URL in its summary.

Only web is exposed through the LoadBalancer service (provided by k3s servicelb); API and PostgreSQL remain internal Services. To reach the app from your own machine, use InstaBox port publishing or a port-forward to the web Service or node port. If the VM has paused, resume it from the dashboard first so the runner comes back online; the queued deployment then runs.

## Inspect and recover

```bash
export KUBECONFIG="$HOME/.kube/config"
export NAMESPACE=crypto-strategy-lab-dev
kubectl -n "$NAMESPACE" get pods
helm list -n "$NAMESPACE"
kubectl -n "$NAMESPACE" logs deploy/api --tail=100
helm test api -n "$NAMESPACE" --logs
```

If startup fails, correct the reported problem and rerun the failed deployment job. No automatic rollback or schema downgrade runs: a migration can leave an updated database even when later startup fails. Use `helm rollback <release> -n "$NAMESPACE"` only after checking database compatibility; chart rollback does not roll back migrations. Do not delete the database PVC for routine recovery. To rebuild the environment from scratch, delete the VM and repeat the provisioning steps above.
