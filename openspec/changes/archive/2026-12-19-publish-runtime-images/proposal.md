# Proposal

## Why

CI builds runtime images but does not publish them for downstream use. Publish the existing backend and web images to GHCR, as requested by the owner.

## What Changes

- Add a reusable image build and publish workflow called by CI after all seven checks pass on pushes to main.
- Publish both images with `sha-<full-commit>` and `latest` tags, using the workflow token.
- Preserve existing job names and restrict package write access to publishing.
- Rename CI to Analyze Code, retaining the seven job names, and deploy its successful main revisions to a self-hosted runner inside the Killercoda dev sandbox.
- Retarget the deployment to the dev environment only; the owner plans three environments, and staging/production deployments remain out of scope.

## Capabilities

### New Capabilities

- `image-publication`: publish verified runtime images with revision traceability.
- `killercoda-deployment`: start the verified runtime images inside the Killercoda dev sandbox.

### Modified Capabilities

None.

## Impact

Changes CI workflows and adds workflow regression coverage and a deployment Compose overlay. No application dependencies, APIs, schemas, Azure deployment, refactors, unrelated renames, upgrades, or cleanup are included. Verification: `Analyze Code / unit`, `Analyze Code / build`, the two publish jobs and their GHCR tags, and `Deploy to Killercoda dev / deploy` with sandbox readiness evidence.

## Reconciliation (2026-12-19)

Image publication now covers pushes to main and dev (#50). The Killercoda deployment capability was descoped at the owner's request and removed by #46-#50 without live sandbox evidence; its delta spec was dropped and deployment is superseded by deploy-azure-aks (#48). The change was archived on 2026-12-19.
