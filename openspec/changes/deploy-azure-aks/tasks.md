# Tasks

## 1. Azure deployment workflow

- [ ] 1.1 Create `.github/workflows/deploy-azure.yml` with Azure authentication, AKS credential retrieval, namespace and Secret creation, ordered Helm installs, runtime smoke tests, and LoadBalancer URL reporting. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Azure / deploy with live AKS evidence recorded in the issue.
- [x] 1.2 Update `charts/web` service exposure to a service-type value with LoadBalancer default and adjust values schemas and render tests. Verify: Analyze Code / unit and Analyze Code / build.

## 2. Killercoda removal and documentation

- [x] 2.1 Delete the Killercoda workflow, operations documentation, and custom runner label configuration; update the local runbook link and chart READMEs. Verify: Analyze Code / docs and Analyze Code / unit.
- [ ] 2.2 Configure Azure deployment repository secrets and document the required Azure cluster and credential prerequisites. Verify: Analyze Code / docs.
