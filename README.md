# Crypto Strategy Lab

Crypto Strategy Lab is a single-user research dashboard for live crypto charts, strategy composition, historical backtests, search, rankings, and news sentiment. The project evaluates software architecture; it does not execute real trades.

Start with the [product and architecture documentation hub](docs/README.md). It links the diagrams, approved UI, OpenSpec requirements, and architectural decisions in reading order.

**Status:** The core MVP (`bootstrap-crypto-strategy-lab`) is implemented and archived: Python/FastAPI API and worker, PostgreSQL with Alembic migrations and least-privilege roles, seven CI quality gates, live Binance ingestion, backtesting, bounded random search, leaderboard, stored news/sentiment, and the Coinbase-styled Light/Dark UI (Realtime four-chart view, Discovery Build & run workbench, leaderboard, runs in range, standalone Backtest view, and News, built with Tailwind CSS v4, shadcn/ui, and Lucide icons). Local recorded-source [verification and limits](docs/operations/pre-v2-benchmark.md) are not a production capacity or exchange-close latency claim. See the [eight-question evidence map](docs/architecture/defense-evidence.md) for observed, simulated, and deferred claims. Azure deployment verification, accepted real local-model inference, and the independent full-defense rehearsal remain outstanding; the [V2 architecture](docs/architecture/refinement-proposal.md) is proposed, not deployed.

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

On Windows PowerShell (with Docker Desktop running PostgreSQL and `backend\.venv` + `web\node_modules` installed), you can launch PostgreSQL, the FastAPI server (`SelectorEventLoop`), the Python worker, and the Vite dev server together via:

```powershell
.\scripts\dev.ps1
# Or skip db-bootstrap if migrations are already initialized:
.\scripts\dev.ps1 -SkipBootstrap
```
