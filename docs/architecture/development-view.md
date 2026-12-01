# Development view

**Scope:** the implemented PR2 scaffold and local workflow following [active design decision 2](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [AGENTS](../../AGENTS.md), and the [GitHub workflow](../../openspec/github-issues.md).

The worker component view documents the approved module boundary:

![Proposed component view 2 diagram](../artifacts/archify/structure/component-view-2.png)

[Editable Archify source](../artifacts/archify/structure/component-view-2.json) | [Interactive view](../artifacts/archify/structure/component-view-2.html)

```text
backend/src/lab/{api.py,worker.py,config.py,kernel/,market/,strategy/,backtest/,search/,leaderboard/,news/,platform/}
backend/tests/{unit/,integration/}
migrations/{alembic.ini,env.py,versions/}
web/{src/,Dockerfile,server.mjs}
docker/postgres/init/
scripts/check_docs.py
```

The API exposes process liveness at `/healthz` and PostgreSQL readiness at `/readyz`. The worker is a separate process role; job handlers are not part of this scaffold. PostgreSQL is the only local stateful service. The initial Alembic revision is intentionally empty. The application database role is not a superuser. API, worker, migration, and web containers run without root; app ports bind to loopback.

## Ubuntu/WSL setup

Use Ubuntu 24.04 or a compatible Ubuntu WSL distribution with Docker Desktop's WSL integration enabled, plus `make`, `python3`, and the OpenSpec CLI. If Node/OpenSpec are installed on Windows but not in WSL, `make spec` uses `cmd.exe` to invoke the Windows CLI. From the repository root in Ubuntu:

```bash
make setup
make up
make status
```

`make setup` creates an ignored `.env` with two random, local-only passwords if they are missing, then builds the pinned development and runtime images. It preserves existing non-empty values. Do not reuse these local values in a deployed environment. `.env.example` contains blank values only; `.env` is ignored by Git.

The local services are available at:

| Service | Address | Health behavior |
| --- | --- | --- |
| API | `http://127.0.0.1:8000/healthz` | Process liveness |
| API | `http://127.0.0.1:8000/readyz` | PostgreSQL connection and `SELECT 1` |
| Web | `http://127.0.0.1:4173/` | Static development shell |
| PostgreSQL | `127.0.0.1:55432` | Docker `pg_isready` check |
| Worker | No host port | Process stays alive; healthcheck probes PostgreSQL |

`make down` stops and removes the project containers and network while preserving its named PostgreSQL volume. Volume deletion is intentionally not part of the normal cleanup command.

## Local validation and PR3 mapping

Run each target from the repository root in Ubuntu/WSL. Python checks run in the pinned validator container; web checks build the pinned Node image. `make validate` runs the complete sequence.

| Local command | Planned PR3 Actions job | Coverage |
| --- | --- | --- |
| `make spec` | `spec` | OpenSpec change validation |
| `make lint` | `lint` | Ruff, Import Linter, ESLint, Ruff format, and Prettier checks |
| `make typecheck` | `lint` | Mypy strict and TypeScript checks |
| `make unit` | `unit` | Backend unit tests |
| `make integration` | `integration` | PostgreSQL, migrations, API, worker, and web smoke tests |
| `make build` | `build` | Backend runtime and web container builds |
| `make web` | `web` | Web build, container health, and HTTP smoke check |
| `make docs` | `docs` | Local Markdown links and heading anchors |

GitHub Actions workflows are not part of PR2. The OpenSpec tasks and Issue #1 remain unchecked until PR3 adds and passes the named jobs. `make format` applies Ruff and Prettier formatting. UI v0.1 remains governed by the approved mockup [`crypto-strategy-lab.html`](../design/mockups/crypto-strategy-lab.html), [design tokens](../design/design-tokens.json), and [approval record](../design/approvals.md); this infrastructure shell does not implement the approved product screens.
