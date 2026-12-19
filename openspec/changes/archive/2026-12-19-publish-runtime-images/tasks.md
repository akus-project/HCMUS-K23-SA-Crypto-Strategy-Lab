# Tasks

## 1. Image publication

- [x] 1.1 Add and integrate the reusable backend/web GHCR workflow with main-only seven-check gating, scoped permissions, commit/latest tags, regression coverage, and removal of any temporary verification files. Verify: Analyze Code / unit, Analyze Code / build, and build-and-publish / publish (backend) and build-and-publish / publish (web), with published GHCR tags and an Actions run URL recorded in the issue.
- [x] 1.2 Rename CI to Analyze Code and its YAML file, retain the seven job names and publication integration, and update regression coverage. Verify: Analyze Code / unit and Analyze Code / build, with an Actions run URL recorded in the issue.
- [x] 1.3 Add main-success-only Killercoda dev deployment of the analyzed revision using a self-hosted runner, image-based Compose overlay, readiness checks, regression tests, and setup/recovery documentation; remove temporary verification files. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Killercoda dev / deploy with live sandbox evidence recorded in the issue. — SUPERSEDED at the owner's request on 2026-12-19 by deploy-azure-aks (#48/#49): the Killercoda sandbox deployment was removed without a successful live run; see design.md reconciliation.

## Verification evidence

Tasks 1.1 and 1.2 are verified by merged PR #44 and passing Analyze Code runs with real GHCR publication (for example run 50469144018; later main and dev runs also published both images). Publishing now covers pushes to main and dev after #50, and the image-publication delta spec was updated to match. Task 1.3 was descoped at the owner's request: the Killercoda deployment never produced live sandbox evidence and its files were removed by #46-#50, so its delta spec was dropped and deployment is superseded by deploy-azure-aks (#48). The change was archived on 2026-12-19 with this reconciliation recorded in design.md and issue #41.
