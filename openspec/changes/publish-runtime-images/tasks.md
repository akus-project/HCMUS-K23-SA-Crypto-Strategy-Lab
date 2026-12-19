# Tasks

## 1. Image publication

- [ ] 1.1 Add and integrate the reusable backend/web GHCR workflow with main-only seven-check gating, scoped permissions, commit/latest tags, regression coverage, and removal of any temporary verification files. Verify: Analyze Code / unit, Analyze Code / build, and build-and-publish / publish (backend) and build-and-publish / publish (web), with published GHCR tags and an Actions run URL recorded in the issue.
- [ ] 1.2 Rename CI to Analyze Code and its YAML file, retain the seven job names and publication integration, and update regression coverage. Verify: Analyze Code / unit and Analyze Code / build, with an Actions run URL recorded in the issue.
- [ ] 1.3 Add main-success-only Killercoda dev deployment of the analyzed revision using a self-hosted runner, image-based Compose overlay, readiness checks, regression tests, and setup/recovery documentation; remove temporary verification files. Verify: Analyze Code / unit, Analyze Code / docs, and Deploy to Killercoda dev / deploy, with an Actions run URL and sandbox readiness evidence recorded in the issue.

## Verification evidence

Local Ubuntu/Docker verification on 2026-12-19 passed: 9 regression cases after failing-first coverage, Actionlint v1.7.12, `make build docs` (cached runtime builds; 87 Markdown files), and targeted Ruff check/format. Strict OpenSpec validation and `git diff --check` passed on Windows. Exact commands are recorded in issue #41. The task remains unchecked pending Actions and actual GHCR publication evidence; no commit or push was requested.

The Killercoda extension passed 16 combined workflow regressions (with the rename and 7 deployment cases failing before implementation), Actionlint v1.7.12 for all three workflows, targeted Ruff checks/formatting, and `make docs` (89 Markdown files). Real Docker Compose validation confirmed SHA-tagged images without build settings, inherited readiness/migration dependencies, loopback API/database ports, one public web binding, a retained project database volume, and missing-SHA rejection. Strict OpenSpec validation and `git diff --check` passed. All three tasks remain unchecked pending Actions and live sandbox evidence; runner registration and sandbox secrets have not been supplied.

The deployment was subsequently retargeted to the dev sandbox at the owner's request (three planned environments): `deploy-killercoda-dev.yml`, `killercoda-dev.compose.yml`, `test_killercoda_dev_deployment.py`, `killercoda-dev-deployment.md`, runner label `killercoda-dev`, secrets `KILLERCODA_DEV_DB_*`, and Compose project `csl-killercoda-dev`. File names in the evidence above reflect this retarget; the renamed files still require their named Actions checks before any task can be checked.
