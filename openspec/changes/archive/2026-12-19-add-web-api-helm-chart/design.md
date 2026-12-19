# Design

## Reuse inventory

- `backend/Dockerfile`: backend runtime image, UID/GID 10001, port 8000.
- `web/Dockerfile`, `web/server.mjs`: web runtime, UID/GID 1000, port 4173, `API_ORIGIN` for HTTP and WebSocket proxying.
- `backend/src/lab/config.py`: database URL supplied through `DATABASE_URL`.
- `backend/src/lab/api.py`: separate `/healthz` and `/readyz` endpoints; in-process market collector.
- `docker-compose.yml`: read-only container filesystems, temporary writable space, dropped capabilities, and health-check timing.
- `.github/workflows/build-publish-images.yml`: paired GHCR image paths and commit tags.

## Context and goals

Package web and API as independent releases, following the owner's request to split the original combined chart. PostgreSQL must already be reachable from the cluster and its schema migrated; workers remain a separately deployed prerequisite for asynchronous jobs. This task creates chart files and local verification, not a live deployment or a replacement for the Compose Killercoda workflow.

## Decisions

Use independent application charts `charts/api` and `charts/web`, each version 0.1.0, with one Deployment, one ClusterIP Service, and its own Helm test Pod. Each chart uses its release name for its Deployment and Service. Values expose a full image repository, independent tag, and optional existing image pull Secrets. API additionally requires `databaseSecret.name` with a configurable key; web requires `apiOrigin`, including an explicit URL for an API in another namespace when desired. Required values start empty and schemas reject missing/invalid inputs. Credentials are never placed in values or generated as manifests.

Keep one API replica with Recreate upgrades because API startup owns an in-process collector with no multi-instance coordination. Web also starts with one replica. Set API liveness/startup to `/healthz`, readiness to `/readyz`, and web probes to `/`. Reuse the Compose health interval/timeout and bounded startup threshold. Set web `API_ORIGIN` from its `apiOrigin` value. Containers run with their existing non-root IDs, read-only root filesystems, a writable `/tmp` emptyDir, no privilege escalation, dropped capabilities, and no mounted service-account token.

Rejected: retaining an umbrella release keeps upgrades coupled contrary to the owner's correction. A shared library chart adds a dependency solely for a small amount of declarative overlap. Bundling PostgreSQL, migration automation, and a worker expands the explicit web/API scope; document their prerequisites instead. No ingress, configurable replicas, autoscaling, resource-size assumptions, new application API, or chart dependency is introduced. Delete the superseded combined chart after preserving its runtime/security settings in the independent charts.

## Files and verification

Each chart contains `Chart.yaml`, `values.yaml`, `values.schema.json`, `templates/deployment.yaml`, `templates/service.yaml`, `templates/tests/smoke.yaml`, `.helmignore`, and `README.md`. Shared render tests live at `charts/tests/test_charts.py`; `charts/README.md` documents installing/upgrading the two releases independently. Helm and Python/PyYAML are existing local verification tools; no application dependency is added. Tests execute actual Helm rendering and assert independent resources/tags, explicit API routing, namespacing/selectors, Secret references, probes, security settings, pull Secrets, and rejection of missing/invalid inputs. Add split-chart tests before replacing the combined chart and observe failure. Verify each `helm package` into a temporary directory and remove the packages afterward.

`Analyze Code / build` is the intended Actions gate. Its current workflow lacks Helm validation; the earlier request for CI-edit approval remains pending. Leave tasks unchecked. API's test Pod checks its own readiness using Python from the API image; web's test Pod checks its own HTTP endpoint using Node from the web image. Neither chart needs the other image for its smoke test. No live cluster mutation is authorized by chart creation.

## Risks and recovery

Missing database credentials, absent Secrets, unmigrated databases, and private-image pull failures prevent readiness. Database data/schema are external and are not removed on uninstall. Recreate upgrades can interrupt API traffic; no high-availability claim is made. An existing worker is required for asynchronous processing. Operators select compatible independent versions and an API URL reachable from web. Chart rollback cannot roll back external database migrations or the other release. Service exposure defaults to internal-only with an explicit port-forward command for access.

## Reconciliation (2026-12-19)

Both charts were merged in PR #45 with passing Analyze Code checks; shared render tests and strict Helm lint pass locally. The planned CI Helm gate was never added and no live cluster helm test ran; at the owner's request these verification gates are superseded by deploy-azure-aks (#48), whose Deploy to Azure Dev job runs helm test for postgres, api, and web on AKS (tracked in issue #48). The web-api-helm delta spec was synced to main specs at archive on 2026-12-19.
