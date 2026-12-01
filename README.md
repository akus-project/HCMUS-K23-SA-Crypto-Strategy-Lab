# Crypto Strategy Lab

Crypto Strategy Lab is a proposed single-user research dashboard for live crypto charts, strategy composition, historical backtests, search, rankings, and news sentiment. The project evaluates software architecture; it does not execute real trades.

Start with the [product and architecture documentation hub](docs/README.md). It links the diagrams, approved UI, OpenSpec requirements, and architectural decisions in reading order.

**Status:** PR2 establishes a minimal Python/FastAPI and React/Vite scaffold, local PostgreSQL with an empty Alembic baseline, and a Docker-based Make validation harness. PR3 adds seven pull-request quality gates; business capabilities remain unimplemented. The UI v0.1 mockup is approved; the scaffold does not implement its product screens.

## Developer setup

Use Ubuntu/WSL with Docker Desktop WSL integration, `make`, `python3`, and the OpenSpec CLI. From the repository root run:

```bash
make setup
make up
make status
```

`make setup` generates local-only passwords in ignored `.env` when they are missing and builds pinned images. Run `make validate` for all local checks. The commands, service URLs, data-preserving cleanup, and seven-job GitHub Actions mapping are in the [development view](docs/architecture/development-view.md).
