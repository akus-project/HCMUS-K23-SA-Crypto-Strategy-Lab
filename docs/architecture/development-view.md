# Development view

**Scope:** the implemented local application and workflow following [active design decision 2](../../openspec/changes/archive/2026-12-19-bootstrap-crypto-strategy-lab/design.md), [AGENTS](../../AGENTS.md), and the [GitHub workflow](../../openspec/github-issues.md).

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

The API exposes process liveness at `/healthz` and PostgreSQL readiness at `/readyz`. The worker is a separate role with a private Unix-socket probe: readiness is based on fresh worker-owned database/lease evidence, while liveness confirms that its event loop can respond. Healthy CPU work does not make the worker unready, and shutdown begins draining before exit. PostgreSQL is the only durable local stateful service; the synthetic issuer generates disposable TLS keys and certificates for dev/CI. The application database role is not a superuser. API, worker, migration, and web containers run without root; the isolated synthetic issuer fixture runs as root only to populate its shared certificate volume. App ports bind to loopback; no issuer port is published.

## Ubuntu/WSL setup

Use Ubuntu 24.04 or a compatible Ubuntu WSL distribution with Docker Desktop's WSL integration enabled, plus `make`, `python3`, and the OpenSpec CLI. If Node/OpenSpec are installed on Windows but not in WSL, `make spec` uses `cmd.exe` to invoke the Windows CLI. From the repository root in Ubuntu:

```bash
make setup
make up
make status
```

`make setup` creates an ignored `.env` with three random, local-only passwords if they are missing, then builds the pinned development and runtime images. It preserves existing non-empty values. Do not reuse these local values in a deployed environment. `.env.example` contains blank values only; `.env` is ignored by Git. The default Compose web build enables synthetic-only PKCE against a private TLS fixture; `web/Dockerfile` defaults to no synthetic browser authorization outside this dev/CI build. The API refuses synthetic-issuer configuration when `LAB_DEPLOYED` is set.

The local services are available at:

| Service | Address | Health behavior |
| --- | --- | --- |
| API | `http://127.0.0.1:8000/healthz` | Process liveness |
| API | `http://127.0.0.1:8000/readyz` | PostgreSQL connection and `SELECT 1` |
| Web | `http://127.0.0.1:4173/` | Synthetic-only research sign-in before the existing dashboard; no live market data |
| PostgreSQL | `127.0.0.1:55432` | Docker `pg_isready` check |
| Worker | No host port | Private socket provides separate liveness/readiness evidence; `docker compose ps` reports the readiness healthcheck |

`make down` stops and removes the project containers and network while preserving its named PostgreSQL volume. Volume deletion is intentionally not part of the normal cleanup command. See the [local operations runbook](../operations/local-runbook.md) for request log correlation, service recovery, and migration rollback limits.

## Local validation and CI mapping

Run each target from the repository root in Ubuntu/WSL. Python checks run in the pinned validator container; web checks build the pinned Node image. `make validate` runs the complete sequence.

| Local command | Actions check | Coverage |
| --- | --- | --- |
| `make spec` | `Analyze Code / spec` | OpenSpec change validation; CI installs OpenSpec 1.13.1 with Node 24.22.3 |
| `make lint` | `Analyze Code / lint` | Ruff, Import Linter, ESLint, Ruff format, and Prettier checks |
| `make typecheck` | `Analyze Code / lint` | Mypy strict and TypeScript checks |
| `make security` | `Analyze Code / lint` | Fixable high/critical dependency vulnerabilities and detected secrets; includes development dependencies |
| `make unit` | `Analyze Code / unit` | Backend unit tests |
| `make integration` | `Analyze Code / integration` | PostgreSQL, migrations, API, worker, and web smoke tests |
| `make build` | `Analyze Code / build` | Backend runtime and web container builds; the web image build runs the frontend behavior tests |
| `make web` | `Analyze Code / web` | Web build, frontend behavior tests, container health, and HTTP smoke check |
| `make docs` | `Analyze Code / docs` | Local Markdown links and heading anchors |

The `Analyze Code` workflow runs these seven jobs independently on pull requests and pushes to `main` and `dev`. Its analysis jobs have read-only repository permission; publishing jobs additionally have package write access. It cancels superseded runs for the same pull request, and uses full-SHA-pinned actions. No project dependency tree is cached; npm's registry cache and Trivy's vulnerability database cache are the only reusable caches. CI Compose credentials are disposable literals for the ephemeral runner and are not secrets or deployment credentials. See the linked OpenSpec issue checklists for feature-level completion and exact-head evidence; [#64](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/issues/64) still has an independent rehearsal outstanding. `make format` applies Ruff and Prettier formatting. The web image build runs `npm run test`; run `cd web && npm ci && npm test` for the same frontend behavior tests locally. The [UI v0.2 approval record](../design/approvals.md) covers the implemented Coinbase Light/Dark views and approved revisions; the [mockup](../design/mockups/crypto-strategy-lab-v0.2.html) and [tokens](../design/mockups/design-tokens-v0.2.json) remain design references. Azure deployment is not verified.
