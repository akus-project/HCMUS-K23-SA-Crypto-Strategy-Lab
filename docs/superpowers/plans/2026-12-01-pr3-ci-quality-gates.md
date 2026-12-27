# PR3 CI and Quality Gates Plan

> **For agentic workers:** Execute this plan inline under Superpowers with test-first validation, one whole-branch review, and a fresh verification before opening the PR.

**Goal:** Add a secure, reproducible GitHub Actions workflow that implements the active OpenSpec gates and proves each local target is enforced on pull requests.

**Architecture:** Use one `CI` workflow with seven independent jobs (`spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs`) so required check names match OpenSpec. Each job runs on Ubuntu 24.04 and calls the existing Make interface; the spec job installs the same pinned OpenSpec CLI used locally. Use read-only token permissions, full-SHA-pinned Actions, PR-safe concurrency cancellation, and a Trivy scan in the lint job. Cache only npm registry artifacts and Trivy's vulnerability database; do not cache executable project dependency trees.

**Tech Stack:** GitHub Actions, Ubuntu 24.04, Docker Compose, Node.js 24.22.3, OpenSpec 1.13.1, Trivy (pinned image), existing Python and web lockfiles.

**Spec:** `openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/tasks.md` tasks 2.1-2.3; `AGENTS.md`; `openspec/config.yaml`; `docs/architecture/security-view.md`; `docs/architecture/quality-attributes.md`.

## Global Constraints

- Preserve the approved React/TypeScript/Vite and Python/FastAPI/PostgreSQL architecture.
- Keep business capabilities, production deployment, and branch protection settings out of PR3.
- Retain the exact planned checks: `CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`, `CI / build`, `CI / web`, `CI / docs`.
- Use no production credentials. Compose receives disposable CI-only DB passwords.
- Keep all OpenSpec task and Issue #1 boxes unchecked until the corresponding Actions runs pass and URLs are recorded.
- Do not broaden workflow token permissions for comments, publishing, or deployment.

## Review Focus

- A PR targeting the PR2 branch must trigger without relying on PR1 or `main` having merged.
- Missing OpenSpec or Docker commands must fail rather than silently skip a check.
- A Compose parse failure caused by missing DB variables must not be mistaken for a product secret; CI values are explicit and disposable.
- Trivy must include development dependencies in `uv.lock`, scan `package-lock.json`, and reject high/critical vulnerabilities and detected secrets.
- Cancellation of superseded runs must not cancel the latest required check.

## Plan

1. Verify PR2 head `c26f3c6`, its fresh `make validate`, clean tracked state, and the linked OpenSpec acceptance contract.
2. Implement one workflow with seven exact job IDs, explicit triggers, concurrency, timeouts, least-privilege permissions, pinned action revisions, and only useful dependency/database caches.
3. Add a reusable local security target/config and update developer/architecture documentation and the OpenSpec evidence section.
4. Run actionlint, OpenSpec validation, local security scan, and `make validate`; inject controlled defects to verify the relevant gates reject them, then restore and rerun.
5. Compare the exact task checklist with Issue #1, record actual Actions run URLs and results, and only check tasks whose local and Actions evidence is complete.
6. Review the full diff with a fresh reviewer, fix any critical/important findings, push the PR3 branch based on PR2, open a review-ready stacked PR, and verify all seven GitHub Actions checks.
