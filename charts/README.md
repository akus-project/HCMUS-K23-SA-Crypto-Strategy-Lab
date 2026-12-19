# Independent Helm charts

Install [API](api/README.md) and [web](web/README.md) as separate Helm releases. Each has its own image tag, Service, and smoke test; upgrading, rolling back, or uninstalling one release does not modify the other. The former combined chart has been replaced.

## Prepare the API database

PostgreSQL must be reachable from Kubernetes and have [the existing migrations](../migrations/alembic.ini) applied. A separately managed worker is required for asynchronous processing. Set `DATABASE_SECRET_FILE` to an existing environment file containing the runtime role's `DATABASE_URL`, then create its namespace and Secret:

```bash
: "${DATABASE_SECRET_FILE:?Set DATABASE_SECRET_FILE to the existing database environment file}"
kubectl create namespace crypto-strategy-lab --dry-run=client -o yaml | kubectl apply -f -
kubectl -n crypto-strategy-lab create secret generic crypto-strategy-lab-database \
  --from-env-file="$DATABASE_SECRET_FILE"
```

An existing suitable Secret can be used directly. Neither chart creates database or registry credentials. For private images, prepare a Kubernetes image pull Secret in each release's namespace and pass `--set-string 'image.pullSecrets[0].name=ghcr'` with its name.

Install API using its [chart instructions](api/README.md), then web using its [chart instructions](web/README.md). Select already published tags independently. For an API release named `api` in the same namespace as web, use `apiOrigin=http://api:8000`; for another namespace, use the API Service's full cluster URL. Web uses this origin for both HTTP and WebSocket proxying.

## Local verification

From the repository root, with Helm, Python 3, and PyYAML available:

```bash
helm lint ./charts/api --strict \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string databaseSecret.name=crypto-strategy-lab-database
helm lint ./charts/web --strict \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string apiOrigin=http://api:8000
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s charts/tests -v
```

Local validation uses Helm 3.21.0. A live `helm test` requires that component's installed release and runtime inputs. The API test checks database readiness through its Service; the web test checks its own HTTP Service without requiring the API image. These charts do not change the Compose-based Killercoda deployment workflow.
