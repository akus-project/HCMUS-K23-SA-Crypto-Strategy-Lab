# Python backend implementation guidance

Applies to Python backend implementation and review, including approved changes under
[`migrations/`](../migrations). Read the [root agent contract](../AGENTS.md) and the active
OpenSpec requirements. Use Python 3.12 and the tools pinned in [pyproject.toml](pyproject.toml).

## API and domain boundaries

- Keep FastAPI request validation, response serialization, and HTTP error mapping at the API
  boundary. Reuse existing typed domain values and validators. Preserve response fields, status
  codes, and null semantics unless the spec changes them. See [api.py](src/lab/api.py).
- Normalize provider data before it enters domain logic. Keep strategy decisions, backtest
  calculations, and ranking independent of HTTP and storage. Follow the Import Linter contracts
  in [pyproject.toml](pyproject.toml) and the [strategy registry design](../docs/architecture/adr/003-ports-and-registry.md).
- Preserve UTC timestamps, numeric precision, and explicit ordering at storage and replay
  boundaries. Use the existing [candle model](src/lab/market/models.py) and preserve stored
  experiment inputs, including the seed where applicable, strategy version, and dataset hash.

## Async work and reliability

- Use async clients in async request handlers. Offload blocking I/O at the boundary, as historical
  candle reads do in [api.py](src/lab/api.py). For approved CPU-heavy background work, follow the
  [API and worker design](../docs/architecture/adr/001-python-two-roles.md).
- Bound concurrency and I/O timeouts. Give each task a lifecycle owner, release connections and
  other resources on exit, and propagate cancellation after cleanup. For durable jobs, follow
  the [PostgreSQL queue design](../docs/architecture/adr/002-postgres-queue.md) and test retry and
  restart behavior when it changes.
- Use [environment-backed configuration](src/lab/config.py) and [structured logging](src/lab/observability.py).
  Preserve request, job, and experiment correlation where available. Keep credentials and raw
  connection URLs out of client errors and logs.

## PostgreSQL and verification

- Bind SQL parameters and scope reads to the full identity used by the feature. Keep related
  writes in a short transaction and let the database enforce approved invariants. See the
  [experiment repository](src/lab/backtest/experiments.py) for atomic experiment and trade writes.
- Use Alembic for approved schema changes and preserve the separation between the migration and
  runtime database roles. Verify any affected upgrade path and grants against PostgreSQL. See
  [test_database_foundation.py](tests/integration/test_database_foundation.py).
- Use deterministic pytest unit tests for domain rules and `httpx.ASGITransport` for HTTP
  behavior, as in [test_api.py](tests/unit/test_api.py). Use PostgreSQL integration tests for
  transaction, constraint, migration, and concurrency behavior. Include the failure paths the
  change touches and assert observable outcomes.
- Run `make lint`, `make typecheck`, and `make unit` in Ubuntu/Docker. Run `make integration` for
  changes that exercise PostgreSQL, migrations, or the running API or worker. Record the commands
  and the Actions checks named by the task. See the [local validation and CI mapping](../docs/architecture/development-view.md#local-validation-and-ci-mapping).

## References

- [FastAPI concurrency and async functions](https://fastapi.tiangolo.com/async/)
- [Python 3.12 tasks, cancellation, and timeouts](https://docs.python.org/3.12/library/asyncio-task.html)
- [Psycopg transaction management](https://www.psycopg.org/psycopg3/docs/basic/transactions.html)
