# Killercoda dev deployment

`Analyze Code` runs the seven analysis jobs and publishes backend/web images for main pushes. After the whole workflow succeeds, `Deploy to Killercoda dev` checks out that run's commit and starts its `sha-<commit>` images on a self-hosted sandbox runner. Pull requests, failed analyses, and foreign repositories do not deploy.

## Prepare the sandbox

1. Start an Ubuntu Killercoda environment. Check `docker info`, `docker compose version`, and `curl --version`; Compose must support `!reset` and `!override` (2.24.4 or newer).
2. In [repository runner settings](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/settings/actions/runners/new), select Linux x64. Run the displayed download, checksum, and extraction commands in the sandbox. Use its current registration token in the sandbox terminal. Add `--labels killercoda-dev` to the displayed `./config.sh` command. If running as root, first run `export RUNNER_ALLOW_RUNASROOT=1`.
3. Start the registered runner with `./run.sh` and keep the process and sandbox active. An unavailable runner leaves deployment queued; the 20-minute execution limit starts once the job runs. Register a new runner when the sandbox expires.
4. Add repository Actions secrets `KILLERCODA_DEV_DB_ADMIN_PASSWORD`, `KILLERCODA_DEV_DB_PASSWORD`, and `KILLERCODA_DEV_DB_MIGRATION_PASSWORD`, using three sandbox-only passwords generated separately with `openssl rand -hex 32`, as in `.env.example`. Keep their values unchanged while reusing the sandbox database volume. No custom GHCR token is needed: deployment uses its read-only workflow token.
5. Merge/push the workflows to main to enable the completion trigger. If branch protection names the old CI checks, update those required-check selections to Analyze Code. The seven analysis job IDs remain unchanged.

Runner registration follows [GitHub's instructions](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners). Killercoda environments are temporary; this workflow targets a demo sandbox, not persistent production hosting. See [Killercoda environment and port documentation](https://killercoda.com/creators).

## Deployment and access

The job pulls the exact analyzed SHA, applies `.github/deploy/killercoda-dev.compose.yml` over the existing Compose configuration, and runs database bootstrap, migrations, API, worker, and web with a 180-second health wait. It never builds application images in the sandbox. API `/readyz` and dashboard HTTP checks must pass before the job reports success and a dashboard link in its summary.

Open that link, or use Killercoda's Traffic/Ports menu for HTTP port **4173**. Only web binds to all sandbox interfaces; API and PostgreSQL retain loopback bindings. Web proxies API and WebSocket traffic internally. Deployments are serialized and keep the `csl-killercoda-dev` database volume. Registry authentication uses an isolated temporary Docker configuration and is removed after the job.

## Inspect and recover

From the runner's checked-out repository root, first export `DB_ADMIN_PASSWORD`, `DB_PASSWORD`, and `DB_MIGRATION_PASSWORD` with the same sandbox credentials, then:

```bash
export COMPOSE_PROJECT_NAME=csl-killercoda-dev
export COMPOSE_FILE=docker-compose.yml:.github/deploy/killercoda-dev.compose.yml
export DEPLOY_IMAGE_PREFIX="ghcr.io/${GITHUB_REPOSITORY,,}"
export DEPLOY_SHA="$(git rev-parse HEAD)"
docker compose ps --all
docker compose logs --tail=100 db-bootstrap migrate api worker web
```

In an interactive terminal, set `GITHUB_REPOSITORY` to the repository's owner/name before these commands. If startup fails, correct the reported problem and rerun the failed deployment job. No automatic rollback or schema downgrade runs: a migration can leave an updated database even when later startup fails. The [local runbook's schema rollback guidance](local-runbook.md#stop-and-recover) applies. Do not delete the named volume for routine recovery. Deliberate code rollback requires a compatible previously published SHA and the same credentials; inspect database compatibility before starting it.
