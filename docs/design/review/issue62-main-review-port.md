# Issue #62 — PR #72 research-acceptance port

Branch: `fix/62-research-acceptance-review` from `origin/main`
`5e02f25cbcce0d74383eb4e23a1d0fe2536dcd82`. The obsolete worktree
remains at `f8ef6bcbac8e65e4a5913f929d211fb6ff01f87c` with its four
commits and uncommitted continuation unchanged. Its packaged search,
browser, history-recovery and 129-test evidence **does not verify this
branch**.

## Ported and locally exercised

- Failure-first terminal-exit tests: shared Backtest/Discovery chart maps a
  forced midnight close to the matching 23:55 candle, keeps ordinary exits
  at their exact next-open timestamp, and does not use a nearest candle.
  Existing Realtime `ChartPanel` marker/context tests continue to pass.
- Failure-first Backtest and Discovery tests exclude wrong-symbol and
  wrong-timeframe candles from selected experiment charts.
- Failure-first ASGI test: search preflight hash runs off the event loop
  before opening the queue connection; validation/hash contract unchanged.
- Failure-first Backtest tests: real `id/state/tested/current_candidate/
  failure_count` search responses, pause/resume, a streamed stale poll body
  after pause, and minimal Edit/Cancel/Save new version. Save posts the
  existing `strategy_id`, retains its category, and keeps v1 selected for
  replay; v2 is separately selectable. The deleted workbench is not restored.

## Windows/offline checks on this branch

Commands run sequentially from the repository root unless noted:

| Command | Result |
| --- | --- |
| `cd web; npm test -- --run` | 12 files, 124 tests passed |
| `cd web; npm run lint` | passed |
| `cd web; npm run format:check` | passed |
| `cd web; npm run typecheck` | passed |
| `cd web; npm run build` | passed; existing Vite native-config/chunk-size warnings |
| `backend/.venv/Scripts/python.exe -m pytest backend/tests/unit/test_api.py -q` | 17 passed |
| `backend/.venv/Scripts/ruff.exe check backend/src backend/sec_news backend/tests scripts backend/prepare_history.py` | passed |
| `cd backend; .venv/Scripts/lint-imports.exe --no-cache` | 2 contracts kept |
| `openspec validate --specs --strict` | 8 passed |
| `openspec validate --changes --strict` | 9 passed |
| `backend/.venv/Scripts/python.exe scripts/check_docs.py --root .` | links valid in 143 files |

The complete Windows backend unit run was bounded at 90 seconds with
`-vv -p no:cacheprovider`; after passing through the first 15% it hung
at `backend/tests/unit/test_azure_deployment.py::
test_secrets_step_fails_before_kubectl_when_secret_missing`. The earlier
baseline `-q` run had also stalled after 37 dots and was stopped. Neither
is a suite pass. The full Ruff format check would reformat the unchanged
`scripts/check_docs.py` on Windows, and mypy reports five unchanged
Windows platform errors in `worker_health.py` and `trace/worker.py`.
These files were not modified to mask platform failures.

## Not verified here

No Docker/WSL or PostgreSQL service was started. The isolated import,
fresh-volume packaged install, two 90-day searches, 11-candidate completion,
ranking/eligibility, four live panels, pause/resume through the packaged
browser, old-version replay through the runtime, integration suite and
Linux Actions checks remain pending. The run IDs and captured screens from
`f8ef6bc` are historical context, not same-branch proof. Keep all #62
implementation checklist entries unchecked and the issue open. A passing
Actions run URL and runtime evidence must be recorded before any task is
marked complete.
