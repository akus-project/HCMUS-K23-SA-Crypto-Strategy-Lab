# Design

## Reuse inventory

- `.github/workflows/ci.yml` (renamed to `analyze-code.yml`): preserve all seven job IDs, disposable credentials, and the pinned checkout action.
- `backend/Dockerfile`: final runtime stage, root build context; API, migration, and worker share this image.
- `web/Dockerfile`: final production stage with `web` build context.
- `backend/tests/unit/`: existing pytest gate; PyYAML is already installed by the locked backend environment through Uvicorn.
- `docker-compose.yml`: validator mounts for repository-level tests.

## Approach

Create `.github/workflows/build-publish-images.yml` with `workflow_call` and a two-entry backend/web matrix. Use the runner's Docker CLI to build the existing final stages, authenticate with `GITHUB_TOKEN` via stdin, and push the commit tag before latest. Image names are `ghcr.io/<lowercase-owner>/<lowercase-repo>/backend` and `/web`. Include OCI source and revision labels. No layer cache or new action is needed.

Analyze Code calls the workflow only on pushes to main, with all seven jobs in `needs`. Keep workflow defaults read-only and grant `packages: write` only to the call and publishing jobs. Repeat the push/main guard in the reusable job. Each matrix job times out after 30 minutes; fail-fast is disabled so an image failure does not cancel the other image. Existing concurrency cancellation remains in effect; partial publication is possible and no atomic multi-image release is claimed.

Rejected: a separate push-triggered workflow could publish before CI passes and would not satisfy the requested CI integration. New Docker actions add pins without being needed for these two native-platform builds.

## Files and verification

New publication workflow plus `backend/tests/unit/test_image_publication.py`; mount `.github` read-only into the Compose validator so the existing unit gate can read workflow entry points. Rename CI and add the call. No application dependency, API, schema, migration, or existing analysis job is removed or replaced.

Regression tests execute the workflow shell with a controlled Docker command to verify lowercase names, build contexts, tags, and stop-on-error behavior without publishing. Configuration checks cover the main-only guard, prerequisite gates, and permission scope. Run them failing-first, then in Ubuntu/Docker, lint the workflows, and validate this change. Actual publishing requires a main push and is left unverified until its Actions run exists. The user authorized the workflow edits and selected GHCR for both images; this supersedes the bootstrap design's read-only-token restriction only for publishing.

## Open questions

None blocking implementation. Package visibility follows GHCR defaults; changing visibility and deploying the images are out of scope.

## Killercoda deployment extension

The owner subsequently requested deployment and selected a self-hosted runner inside Killercoda. This extends the scope above to sandbox deployment and renames the CI display name to Analyze Code, overriding the bootstrap workflow-name convention. Historical CI evidence remains historical; current verification uses Analyze Code.

The owner later planned three deployment environments and retargeted this deployment to the dev sandbox: workflow `Deploy to Killercoda dev` (`deploy-killercoda-dev.yml`), runner label `killercoda-dev`, secrets `KILLERCODA_DEV_DB_*`, and Compose project `csl-killercoda-dev`. Staging and production deployments remain out of scope; each future environment needs its own runner, secrets, and Compose project.

Reuse the base `docker-compose.yml` service configuration and `web/server.mjs` API proxy. Add `.github/deploy/killercoda-dev.compose.yml` to replace builds with SHA-tagged GHCR images and expose only web on sandbox port 4173; API/database host bindings remain loopback. Compose `!reset` clears build settings and `!override` replaces the web port binding. Require Compose 2.24.4 or newer. No copied service definitions, application changes, new dependencies, or Azure configuration are needed.

Add `.github/workflows/deploy-killercoda-dev.yml` triggered by completed Analyze Code runs on main. Its job checks success, original push event, main branch, and same source repository before scheduling on `[self-hosted, linux, x64, killercoda-dev]`. Checkout `workflow_run.head_sha` and pull the matching immutable image tags, never latest or the deployment workflow's default SHA. Grant contents/packages read only. Serialize with a constant concurrency group and do not cancel an active migration. Job timeout is 20 minutes; Compose waits up to 180 seconds. Each sandbox runner must have working Docker/Compose and curl.

Configure repository secrets `KILLERCODA_DEV_DB_ADMIN_PASSWORD`, `KILLERCODA_DEV_DB_PASSWORD`, and `KILLERCODA_DEV_DB_MIGRATION_PASSWORD` with sandbox-only values retained across deployments. Fail before startup if missing. Use the automatic workflow token to pull GHCR images and an isolated temporary Docker configuration; log out on exit. Compose runs database bootstrap and migrations before API/worker, retains its named database volume, and starts web. Check API readiness and dashboard HTTP before reporting the Killercoda dev port URL.

Rejected: SSH/tunnel deployment requires an extra connection and secrets that the selected in-sandbox runner avoids. Building on the sandbox duplicates analysis and does not deploy the published revision. Automatic rollback is excluded because schema downgrade can delete stored results. A failed update can leave partially updated services; preserve the volume and diagnose logs before retrying. The sandbox and runner expire together; an offline runner leaves the job queued until GitHub's queue limit or cancellation, before the running-job timeout applies.

New files also include `backend/tests/unit/test_killercoda_dev_deployment.py`, `.github/actionlint.yaml` declaring the custom runner label for validation, and `docs/operations/killercoda-dev-deployment.md`. Update `AGENTS.md` and the development-view check mapping to point to Analyze Code; retain historical evidence. Tests cover guards, revision selection, image settings, and deployment command ordering/failures; verify the merged Compose model with real Docker Compose and disposable values. Live runtime acceptance requires the user's registered sandbox runner and configured secrets. Branch protection may need its required workflow check labels updated after the explicit rename; repository settings are not changed by these files.

## Reconciliation (2026-12-19)

Publishing was extended to pushes to main and dev by #50 (analyze-code.yml triggers and build-publish-images.yml guards); the image-publication delta spec was updated to match. The Killercoda deployment extension was descoped at the owner's request: deploy-killercoda-dev.yml, the Compose overlay, its regression tests, .github/actionlint.yaml, and docs/operations/killercoda-dev-deployment.md were removed by #46-#50 without a successful live sandbox run (the runner was never registered). The killercoda-deployment delta spec was dropped; sandbox deployment is superseded by deploy-azure-aks (#48). Issue #41 was closed with this reconciliation after archive.
