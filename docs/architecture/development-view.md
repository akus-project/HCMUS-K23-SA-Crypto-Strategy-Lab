# Development view

**Scope:** planned source organization and verification workflow from [active design decision 2](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [AGENTS](../../AGENTS.md) and [GitHub workflow](../../openspec/github-issues.md). The directories below are proposed and do not currently exist.

The worker component view illustrates the proposed module boundary; the source tree below has not been created.

![Proposed component view 2 diagram](../artifacts/archify/structure/component-view-2.png)

[Editable Archify source](../artifacts/archify/structure/component-view-2.json) | [Interactive view](../artifacts/archify/structure/component-view-2.html)

```text
backend/pyproject.toml
backend/src/lab/{api.py,worker.py,kernel/,market/,strategy/,backtest/,search/,leaderboard/,news/,platform/}
backend/tests/
migrations/
web/
docs/architecture/ and docs/design/
openspec/changes/bootstrap-crypto-strategy-lab/
```

FastAPI request models and SQLAlchemy models stay in adapters. Services depend on domain objects and consumer ports; adapters depend inward. Strategy plugins are pure and cannot import I/O, database or framework packages. Import Linter contracts and Ruff are planned, with pytest unit, contract, golden and integration tests; no test suite or CI workflow exists yet. Docker on Ubuntu is the local target, but exact setup commands should be recorded only after implementation. The active change's [`tasks.md`](../../openspec/changes/bootstrap-crypto-strategy-lab/tasks.md) mirrors Issue #1 and maps the scaffold, CI, and capability workstreams to acceptance evidence. Task checkboxes remain unchecked until the named Actions job and local evidence pass. No lockfile or dependencies have been installed. The [framework inventory](../proposal/frameworks_libraries_suggestion.md) lists proposed packages, not verified compatible versions. Capability-specific decisions are recorded in the [decision gates](decision-gates.md).
