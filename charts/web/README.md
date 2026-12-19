# Web Helm chart

Installs one web Deployment and a Service on port 4173, both named after the release. Requires an explicit API origin reachable from its Pods; the API can be managed independently or installed in another namespace. The chart has no API chart dependency or database settings.

From the repository root, select a source commit whose web image is published, then:

```bash
helm upgrade --install web ./charts/web \
  --namespace crypto-strategy-lab --create-namespace \
  --set-string image.tag="sha-$(git rev-parse HEAD)" \
  --set-string apiOrigin=http://api:8000 \
  --wait --timeout 5m
helm test web --namespace crypto-strategy-lab --logs
kubectl -n crypto-strategy-lab port-forward service/web 4173:4173
```

Open `http://127.0.0.1:4173`. Replace `apiOrigin` with the actual API URL if its Service name or namespace differs. The Service uses type `LoadBalancer` by default so the app receives a public URL on AKS; set `--set service.type=ClusterIP` for internal-only access.

| Value | Purpose |
| --- | --- |
| `image.repository` | Defaults to `ghcr.io/akus-project/hcmus-k23-sa-crypto-strategy-lab/web` |
| `image.tag` | Required independently selected published tag; empty by default |
| `image.pullSecrets` | Optional existing registry Secret name references |
| `apiOrigin` | Required API origin URL for HTTP and WebSocket proxying; empty by default |
| `service.type` | Service type; defaults to `LoadBalancer`, `ClusterIP` for internal-only |

Probes and the Helm smoke test check web HTTP `/`; they do not claim the upstream API is healthy. The container uses UID/GID 1000, a read-only root filesystem, writable `/tmp`, dropped capabilities, and no service-account token. The smoke test uses Node from the web image and needs no API image.

Use `helm status web -n crypto-strategy-lab` and `kubectl -n crypto-strategy-lab logs web-smoke` to inspect failures. Failed test Pods remain until the next test run. Use `helm history web -n crypto-strategy-lab` and `helm rollback web -n crypto-strategy-lab` for an earlier compatible web revision. `helm uninstall web -n crypto-strategy-lab` leaves the API and PostgreSQL releases and external data untouched.
