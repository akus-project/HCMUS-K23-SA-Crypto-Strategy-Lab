# Killercoda dev deployment

`Analyze Code` runs the seven analysis jobs and publishes backend/web images for main pushes. After the whole workflow succeeds, `Deploy to Killercoda dev` checks out that run's commit and installs the full stack with Helm into k3s on the dev sandbox: PostgreSQL with role bootstrap, migrations, API, worker, and web. Pull requests, failed analyses, and foreign repositories do not deploy.

## Prepare the sandbox

1. Start an Ubuntu Killercoda environment. Install k3s, which includes `kubectl`:

   ```bash
   curl -sfL https://get.k3s.io | sh -
   ```

   Install Helm 3.21.0:

   ```bash
   curl -fsSL https://get.helm.sh/helm-v3.21.0-linux-amd64.tar.gz -o /tmp/helm.tgz
   tar -xzf /tmp/helm.tgz -C /tmp
   sudo install /tmp/linux-amd64/helm /usr/local/bin/helm
   ```

   Verify `kubectl get nodes` and `helm version --short` work. Pin a k3s version after verifying it in the sandbox.
2. In [repository runner settings](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/settings/actions/runners/new), select Linux x64. Run the displayed download, checksum, and extraction commands in the sandbox. Use its current registration token in the sandbox terminal. Add `--labels killercoda-dev` to the displayed `./config.sh` command. If running as root, first run `export RUNNER_ALLOW_RUNASROOT=1`.
3. The workflow reads the cluster kubeconfig from `/etc/rancher/k3s/k3s.yaml`. Run the runner as root, or copy that file to a location readable by the runner user and adjust the workflow `KUBECONFIG` value. Start the registered runner with `./run.sh` and keep the process and sandbox active. An unavailable runner leaves deployment queued; the 20-minute execution limit starts once the job runs. Register a new runner when the sandbox expires.
4. Repository Actions secrets `KILLERCODA_DEV_DB_ADMIN_PASSWORD`, `KILLERCODA_DEV_DB_PASSWORD`, and `KILLERCODA_DEV_DB_MIGRATION_PASSWORD` supply the database passwords. The workflow creates the namespace, database Secrets, init ConfigMap, and GHCR registry Secret at deploy time; no credential values are stored in the repository. Keep secret values unchanged while reusing the sandbox database volume. No custom GHCR token is needed: deployment uses its read-only workflow token.
5. Merge/push the workflows to main to enable the completion trigger. If branch protection names the old CI checks, update those required-check selections to Analyze Code. The seven analysis job IDs remain unchanged.

Runner registration follows [GitHub's instructions](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners). Killercoda environments are temporary; this workflow targets a demo sandbox, not persistent production hosting. See [Killercoda environment and port documentation](https://killercoda.com/creators).

## Deployment and access

The job pulls the exact analyzed SHA, creates the `crypto-strategy-lab` namespace and its Secrets and ConfigMap, then installs `postgres`, `api`, and `web` with `helm upgrade --install --wait` in that order. Helm hooks run role bootstrap after the PostgreSQL install and migrations before the API and worker start. It never builds application images in the sandbox. The job runs `helm test` for all three releases, checks Deployment rollouts and the web node port, and reports a dashboard link in its summary.

Open that link, or use Killercoda's Traffic/Ports menu for HTTP node port **30473**. Only web is exposed outside the cluster; API and PostgreSQL remain internal Services. Web proxies API and WebSocket traffic internally. Deployments are serialized and keep the k3s local-path database volume. Registry authentication uses a Kubernetes docker-registry Secret created from the workflow token.

## Inspect and recover

From the runner's checked-out repository root, with `KUBECONFIG=/etc/rancher/k3s/k3s.yaml`:

```bash
export NAMESPACE=crypto-strategy-lab
kubectl -n "$NAMESPACE" get pods
helm list -n "$NAMESPACE"
kubectl -n "$NAMESPACE" logs deploy/api --tail=100
kubectl -n "$NAMESPACE" logs deploy/api-worker --tail=100
helm test api -n "$NAMESPACE" --logs
```

If startup fails, correct the reported problem and rerun the failed deployment job. No automatic rollback or schema downgrade runs: a migration can leave an updated database even when later startup fails. Use `helm rollback <release> -n "$NAMESPACE"` only after checking database compatibility; chart rollback does not roll back migrations. The [local runbook's schema rollback guidance](local-runbook.md#stop-and-recover) applies. Do not delete the database PVC for routine recovery. Database data is retained across redeployments in the same sandbox but is lost when the sandbox expires; after a new sandbox, reinstall k3s and redeploy.
