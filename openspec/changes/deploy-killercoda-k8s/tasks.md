# Tasks

## 1. Charts

- [ ] 1.1 Add `charts/postgres` with StatefulSet, headless Service, ConfigMap carrying the existing role-init script, and PVC, using the pinned PostgreSQL image; add render coverage. Verify: Analyze Code / unit and Analyze Code / build.
- [ ] 1.2 Extend `charts/api` with the migration Job and worker Deployment, and `charts/web` with node-port exposure; update values schemas and render tests. Verify: Analyze Code / unit and Analyze Code / build.

## 2. Deployment workflow and documentation

- [ ] 2.1 Rewrite `deploy-killercoda-dev.yml` for k3s: create the namespace and Secrets from repository secrets, install postgres/api/web with Helm in order, run `helm test`, check health, and report the dashboard URL; delete the Compose overlay. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Killercoda dev / deploy with live sandbox evidence recorded in the issue.
- [ ] 2.2 Update chart READMEs and the operations documentation with k3s, kubectl, and helm setup and recovery commands. Verify: Analyze Code / docs.
- [ ] 2.3 Remove dead code and temporary files from the replaced Compose deployment path. Verify: Analyze Code / docs and Analyze Code / unit.
