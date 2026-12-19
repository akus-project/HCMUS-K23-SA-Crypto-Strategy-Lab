# Tasks

## 1. Azure deployment workflow

- [ ] 1.1 Create `.github/workflows/deploy-azure.yml` with Azure authentication, AKS credential retrieval, namespace and Secret creation, ordered Helm installs, runtime smoke tests, and LoadBalancer URL reporting. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Azure / deploy with live AKS evidence recorded in the issue.
- [x] 1.2 Update `charts/web` service exposure to a service-type value with LoadBalancer default and adjust values schemas and render tests. Verify: Analyze Code / unit and Analyze Code / build.

## 2. Killercoda removal and documentation

- [x] 2.1 Delete the Killercoda workflow, operations documentation, and custom runner label configuration; update the local runbook link and chart READMEs. Verify: Analyze Code / docs and Analyze Code / unit.
- [ ] 2.2 Configure Azure deployment repository secrets and document the required Azure cluster and credential prerequisites. Verify: Analyze Code / docs.

## 3. Dev default branch and environment preparation

- [x] 3.1 Make `dev` the default branch and automatic deployment target: rename the workflow to `Deploy to Azure Dev`, deploy successful dev analyses into namespace `crypto-strategy-lab-dev`, switch the repository default branch to `dev`, and extend Analyze Code and image publication triggers to `dev`. Verify: Analyze Code / unit and Analyze Code / docs.
- [x] 3.2 Prepare staging and prod environments: create GitHub Environments `dev`, `staging`, and `prod`, add manual workflow dispatch with environment and revision inputs, and document per-environment namespaces, secrets, variables, and AKS prerequisites. Verify: Analyze Code / unit and Analyze Code / docs.
