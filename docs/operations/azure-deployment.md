# Azure deployment

`Analyze Code` runs the seven analysis jobs and publishes backend/web images for main pushes. After the whole workflow succeeds, `Deploy to Azure` checks out that run's commit, authenticates to Azure, and installs the full stack with Helm onto AKS: PostgreSQL with role bootstrap, migrations, API, worker, and web. Pull requests, failed analyses, and foreign repositories do not deploy.

## Prerequisites

The workflow does not provision Azure infrastructure. Create these resources once:

1. An Azure subscription, resource group, and AKS cluster. For a development cluster:

   ```bash
   az group create --name crypto-strategy-lab --location <region>
   az aks create --resource-group crypto-strategy-lab --name crypto-strategy-lab --tier Free --node-count 1 --generate-ssh-keys
   ```

   The Free tier has free cluster management for development workloads; node compute, storage, and the load balancer are paid resources.
2. A service principal with contributor access to the resource group:

   ```bash
   az ad sp create-for-rbac --name crypto-strategy-lab-deploy --role contributor --scopes /subscriptions/<subscription-id>/resourceGroups/crypto-strategy-lab --sdk-auth
   ```

   Record the client ID, client secret, tenant ID, and subscription ID.
3. Repository configuration in GitHub:
   - Secrets: `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_DB_ADMIN_PASSWORD`, `AZURE_DB_PASSWORD`, and `AZURE_DB_MIGRATION_PASSWORD`.
   - Variables: `AZURE_RESOURCE_GROUP` and `AZURE_AKS_CLUSTER_NAME` with the resource group and cluster names.

   The database passwords can be generated separately with `openssl rand -hex 32`. The workflow fails before making changes when a required secret or variable is missing.

## Deployment and access

The job checks out the analyzed SHA, installs Helm 3.21.0 and kubectl on the GitHub-hosted runner, logs in to Azure, fetches AKS credentials, creates the `crypto-strategy-lab` namespace and its Secrets and ConfigMap, then installs `postgres`, `api`, and `web` with `helm upgrade --install --wait` in that order. Helm hooks run role bootstrap after the PostgreSQL install and migrations before the API and worker start. The job runs `helm test` for all three releases, checks Deployment rollouts, and reports the web LoadBalancer public URL in its summary.

Only web is exposed publicly through the LoadBalancer; API and PostgreSQL remain internal Services. Web proxies API and WebSocket traffic internally. Deployments are serialized and keep the AKS persistent volume claim. Registry authentication uses a Kubernetes docker-registry Secret created from the workflow token.

## Inspect and recover

```bash
export NAMESPACE=crypto-strategy-lab
az aks get-credentials --resource-group <resource-group> --name <cluster-name>
kubectl -n "$NAMESPACE" get pods
helm list -n "$NAMESPACE"
kubectl -n "$NAMESPACE" logs deploy/api --tail=100
helm test api -n "$NAMESPACE" --logs
```

If startup fails, correct the reported problem and rerun the failed deployment job. No automatic rollback or schema downgrade runs: a migration can leave an updated database even when later startup fails. Use `helm rollback <release> -n "$NAMESPACE"` only after checking database compatibility; chart rollback does not roll back migrations. The [local runbook's schema rollback guidance](local-runbook.md#stop-and-recover) applies. Do not delete the database PVC for routine recovery.
