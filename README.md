# Crypto Strategy Lab

Crypto Strategy Lab is a proposed single-user research dashboard for live crypto charts, strategy composition, historical backtests, search, rankings, and news sentiment. The project evaluates software architecture; it does not execute real trades.

Start with the [product and architecture documentation hub](docs/README.md). It links the diagrams, approved UI, OpenSpec requirements, and architectural decisions in reading order.

**Status:** PR2 establishes a minimal Python/FastAPI and React/Vite scaffold, local PostgreSQL with an empty Alembic baseline, and a Docker-based Make validation harness. PR3 adds seven pull-request quality gates. The realtime dashboard slice renders the v0.1 shell with four independent chart contexts and frontend behavior tests; UI v0.2 is approved as the light instrument-ledger redesign target. Live market data, overlays, leaderboard/news screens, and the remaining business capabilities are unimplemented.

## Developer setup

Use Ubuntu/WSL with Docker Desktop WSL integration, `make`, `python3`, and the OpenSpec CLI. From the repository root run:

```bash
make setup
make up
make status
```

`make setup` generates local-only passwords in ignored `.env` when they are missing and builds pinned images. Run `make validate` for all local checks. The commands, service URLs, data-preserving cleanup, and seven-job GitHub Actions mapping are in the [development view](docs/architecture/development-view.md).

To validate while another local stack owns the default loopback ports, isolate this Compose project and bind its host ports to a separate loopback address:

```bash
COMPOSE_PROJECT_NAME=csl-validation HOST_BIND_IP=127.0.0.2 make validate
```

This keeps the default service URLs unchanged for normal setup while giving the validation stack separate containers, volumes, and host bindings. Use the same `COMPOSE_PROJECT_NAME` with `make down` to remove only that stack.

In WSL, keep the checkout under the Linux filesystem (for example, `~/src/HCMUS-K23-SA-Crypto-Strategy-Lab`) rather than `/mnt/<drive>`. The full recursive Make workflow is verified there; this environment loses Make's working directory when the checkout is on DrvFS.
