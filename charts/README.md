# Independent Helm charts

Install [PostgreSQL](postgres/README.md), [API](api/README.md), and [web](web/README.md) as separate Helm releases. Each has its own image tag, Service, and smoke test; upgrading, rolling back, or uninstalling one release does not modify the others. The former combined chart has been replaced.

## Prepare the database prerequisites

The deployment workflow creates the namespace, Secrets, and ConfigMap automatically. For manual installs, create them first. PostgreSQL must be reachable from Kubernetes and have the existing migrations applied. A separately managed worker is required for asynchronous processing; the API chart now includes that worker Deployment.

```bash
: "${DATABASE_SECRET_FILE:?Set DATABASE_SECRET_FILE to the existing database environment file}"
kubectl create namespace crypto-strategy-lab --dry-run=client -o yaml | kubectl apply -f -
kubectl -n crypto-strategy-lab create secret generic crypto-strategy-lab-database \
  --from-env-file="$DATABASE_SECRET_FILE"
```

For the PostgreSQL chart, also create the `crypto-strategy-lab-postgres` Secret with `POSTGRES_PASSWORD`, `DB_PASSWORD`, and `DB_MIGRATION_PASSWORD` keys and the `crypto-strategy-lab-init` ConfigMap from `docker/postgres/init/10-create-app-role.sh`. Neither chart creates database or registry credentials. For private images, prepare a Kubernetes image pull Secret in each release's namespace and pass `--set-string 'image.pullSecrets[0].name=ghcr'` with its name.

Install PostgreSQL, then API, then web using their chart instructions. Helm hook ordering runs the database bootstrap after the PostgreSQL install and migrations before the API and worker start. Select already published tags independently. For an API release named `api` in the same namespace as web, use `apiOrigin=http://api:8000`; for another namespace, use the API Service's full cluster URL. Web uses this origin for both HTTP and WebSocket proxying. The web Service uses type `LoadBalancer` by default so the app receives a public URL on AKS; set `service.type=ClusterIP` for internal-only access.

## Local verification

From the repository root, with Helm, Python 3, and PyYAML available:

```bash
helm lint ./charts/postgres --strict \
  --set-string auth.secretName=crypto-strategy-lab-postgres \
  --set-string init.configMapName=crypto-strategy-lab-init
helm lint ./charts/api --strict \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string databaseSecret.name=crypto-strategy-lab-database \
  --set-string migrationDatabaseSecret.name=crypto-strategy-lab-migrator
helm lint ./charts/web --strict \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string apiOrigin=http://api:8000
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s charts/tests -v
```

Local validation uses Helm 3.21.0. A live `helm test` requires that component's installed release and runtime inputs. The Azure deployment workflow installs these charts onto AKS; the base Compose file remains for local development.
