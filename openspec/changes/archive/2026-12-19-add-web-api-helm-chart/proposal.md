# Proposal

## Why

The published web and API images need independent Kubernetes installation packages. Provide separate Helm charts so either component can be installed, upgraded, or rolled back without releasing the other.

## What Changes

- Add web/API Deployments and internal Services with release-specific names and existing health endpoints.
- Accept independent image repositories/tags and optional existing image pull Secrets; API uses an existing database Secret and web takes an explicit API origin URL.
- Add render tests, a Helm runtime smoke test, and installation documentation.

## Capabilities

### New Capabilities

- `web-api-helm`: install and verify independent web and API releases in Kubernetes.

### Modified Capabilities

None.

## Impact

Replace `charts/crypto-strategy-lab/` with `charts/api/`, `charts/web/`, shared render tests, and installation documentation. No application changes, dependencies, migrations, PostgreSQL/worker provisioning, ingress, Azure infrastructure, workflow rewiring, or unrelated cleanup. Local proof is Helm lint, rendered-manifest tests, and separate chart packages. Required Actions evidence: `Analyze Code / build`; adding chart validation still requires CI-edit approval. A real `helm test` requires the appropriate prepared cluster/runtime inputs.

## Reconciliation (2026-12-19)

Implementation is complete and merged (PR #45). The CI Helm gate and live cluster helm test were never produced; at the owner's request they are superseded by deploy-azure-aks (#48), which runs helm test on AKS. The web-api-helm spec was synced to main specs at archive on 2026-12-19.
