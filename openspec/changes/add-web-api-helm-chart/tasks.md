# Tasks

## 1. Independent web/API charts

- [ ] 1.1 Add the standalone API chart with image/database Secret input validation, its Deployment/Service, health/security settings, smoke test, render coverage, and install/recovery documentation. Verify: Analyze Code / build with API Helm lint, render tests, and package verification, plus helm test for the API release on a prepared cluster; record Actions and runtime evidence in the issue.
- [ ] 1.2 Add the standalone web chart with independent image/API-origin inputs, its Deployment/Service, health/security settings, smoke test, render coverage, and install/recovery documentation; verify independent routing/packages and remove the combined chart and temporary artifacts. Verify: Analyze Code / build with web Helm lint, render tests, and package verification, plus helm test for the web release on a prepared cluster; record Actions and runtime evidence in the issue.

## Combined-chart verification — superseded by the split

Ubuntu/WSL with Helm 3.21.0 passed all five render tests, including schema rejection of missing/invalid values; the four positive render tests failed before the chart existed. Strict Helm lint passed for both the source chart and its temporary packaged archive. Archive inspection confirmed the runtime smoke hook is included and Python test/cache files are excluded; the temporary package was removed. Docker validator Ruff checks/formatting passed. Markdown validation with the chart mounted passed for 94 files. Strict OpenSpec validation and `git diff --check` passed on Windows.

Both tasks remain unchecked. The existing Analyze Code build job has no Helm gate; CI workflow changes await approval. No cluster deployment or live `helm test` was performed. Exact local commands and pending evidence are recorded in issue #43.

## Independent-chart verification — 2026-12-19

All five shared test cases passed for both charts after failing before the split, covering standalone resources, independent tags/releases, explicit cross-namespace API origin, selectors, Secret references, probes/security, image pull Secrets, input schemas, and per-chart smoke tests. Strict Helm lint passed for each source chart and packaged archive. Each archive contains only its own chart and smoke test; temporary archives were removed. Docker validator Ruff checks/formatting passed. Markdown validation passed for 96 files; strict OpenSpec validation and `git diff --check` passed. The combined chart was removed. Both task rows remain unchecked pending CI-edit approval, Actions runs, and live per-release Helm test evidence.
