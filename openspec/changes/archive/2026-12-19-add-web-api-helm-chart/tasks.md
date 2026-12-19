# Tasks

## 1. Independent web/API charts

- [x] 1.1 Add the standalone API chart with image/database Secret input validation, its Deployment/Service, health/security settings, smoke test, render coverage, and install/recovery documentation. Verify: Analyze Code / build with API Helm lint, render tests, and package verification, plus helm test for the API release on a prepared cluster; record Actions and runtime evidence in the issue. — Implementation verified by Analyze Code / build and local Helm lint/render tests; the live cluster helm test gate is superseded by deploy-azure-aks (#48), which runs helm test on AKS (tracked in issue #48).
- [x] 1.2 Add the standalone web chart with independent image/API-origin inputs, its Deployment/Service, health/security settings, smoke test, render coverage, and install/recovery documentation; verify independent routing/packages and remove the combined chart and temporary artifacts. Verify: Analyze Code / build with web Helm lint, render tests, and package verification, plus helm test for the web release on a prepared cluster; record Actions and runtime evidence in the issue. — Implementation verified by Analyze Code / build and local Helm lint/render tests; the live cluster helm test gate is superseded by deploy-azure-aks (#48), which runs helm test on AKS (tracked in issue #48).

## Reconciliation (2026-12-19)

Both charts were merged in PR #45 with passing Analyze Code checks; shared render tests and strict Helm lint pass locally and the combined chart was removed. The original verification gates (a CI Helm step and a live cluster helm test) were never produced; at the owner's request they are superseded by deploy-azure-aks (#48), whose Deploy to Azure Dev job runs helm test for postgres, api, and web on AKS once Azure credentials and a cluster exist. The web-api-helm delta spec was synced to main specs at archive on 2026-12-19.
