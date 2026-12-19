# Tasks

## 1. Charts

- [x] 1.1 Add `charts/postgres` with StatefulSet, headless Service, ConfigMap carrying the existing role-init script, and PVC, using the pinned PostgreSQL image; add render coverage. Verify: Analyze Code / unit and Analyze Code / build.
- [x] 1.2 Extend `charts/api` with the migration Job and worker Deployment, and `charts/web` with node-port exposure; update values schemas and render tests. Verify: Analyze Code / unit and Analyze Code / build. — Web exposure was later changed from nodePort to service.type LoadBalancer by #49; see design.md reconciliation.

## 2. Deployment workflow and documentation

- [x] 2.1 Rewrite `deploy-killercoda-dev.yml` for k3s: create the namespace and Secrets from repository secrets, install postgres/api/web with Helm in order, run `helm test`, check health, and report the dashboard URL; delete the Compose overlay. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Killercoda dev / deploy with live sandbox evidence recorded in the issue. — SUPERSEDED at the owner's request on 2026-12-19 by deploy-azure-aks (#48/#49): the k3s sandbox workflow was removed without a successful live run; see design.md reconciliation.
- [x] 2.2 Update chart READMEs and the operations documentation with k3s, kubectl, and helm setup and recovery commands. Verify: Analyze Code / docs. — SUPERSEDED: the Killercoda operations doc was removed by #49 and replaced by the Azure deployment documentation.
- [x] 2.3 Remove dead code and temporary files from the replaced Compose deployment path. Verify: Analyze Code / docs and Analyze Code / unit.

## Reconciliation (2026-12-19)

The charts and workflow were merged in PR #47 with passing Analyze Code / unit, / build, and / docs checks. The k3s sandbox deployment and its operations guide were later removed by #48/#49 without a successful live sandbox run, and the web nodePort was replaced by service.type LoadBalancer in #49. At the owner's request, tasks 2.1 and 2.2 are recorded as superseded by deploy-azure-aks (#48). The killercoda-k8s-deployment delta spec was dropped at archive because its deployment behavior no longer exists; deployment is now specified by azure-aks-deployment (#48). The change was archived on 2026-12-19.
