# Issue #62 — merged-main verification and closeout index

The accepted source is merged `main` at
`5f2c38b9e27812d0683e66e73b268b15d8d0a6c8`. The
[Analyze Code run 51793488424](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/51793488424)
has that exact `headSha` and passed `unit`, `integration`, `docs`, `spec`,
`build`, `web` and `lint` (plus both image-publishing jobs). Those jobs test
source and build images; they do **not** prove that a CI-published GHCR image
was pulled and exercised. The [native trial](issue62-native-acceptance.md)
and [locally packaged trial](issue62-packaged-acceptance.md) distinguish the
two runtime paths.

| Task | Required check(s) in the exact-SHA run | Focused source evidence and runtime gate |
| --- | --- | --- |
| 1.1 | `unit`, `integration` | `backend/tests/unit/test_archive.py`: checksum/sidecar/missing archive, gaps, duplicates, non-final bars and invalid OHLCV; `backend/tests/integration/test_history_preparation.py::test_invalid_input_is_rejected_before_any_insert` asserts no write was attempted. These negative cases were **not separately run in the packaged trial**. |
| 1.2 | `integration` | `test_preparation_is_repeatable_and_preserves_minute_cursor`, `test_conflicting_row_rolls_back_all_new_rows` (both final and non-final conflicts), `test_changed_readback_rolls_back`; native and packaged trials each repeated the real pinned import and compared the final row count/hash/cursor. Conflict injection was **not separately run in the packaged trial**. |
| 1.3 | `docs`, `integration` | [Local runbook](../../operations/local-runbook.md) documents an isolated empty-volume command under “Prepare the pinned historical demo.” `test_pinned_preparation_command_preserves_cursor` and `test_prepared_history_normal_experiment_requests` ran opt-in in the packaged validator: HTTP 400 for an incomplete range; 200 for short, full and repeated full requests. Opt-in tests normally skip without pinned archives; the retained packaged run executed them. |
| 2.1 | `build`, `web` | `web/src/components/ExperimentChart.test.tsx` anchors midnight to the 23:55 candle without rewriting the trade timestamp and rejects a nonmatching candle; `Backtest.test.tsx` and `Discovery.test.tsx` filter wrong-symbol and wrong-timeframe candles in the selected experiment chart. `ChartPanel.trade.test.tsx` checks both mismatches and exact final-close mapping for Realtime; `App.test.tsx` checks context mismatch before trace requests. Browser selected a persisted terminal trade. Manual context-mismatch regressions were **not** performed in the packaged browser. |
| 2.2 | `web`, `integration` | Packaged screenshots and saved run records show four distinct live contexts, an immutable MA v2 edit and two matching seed-42, 11-candidate searches. |
| 2.3 | `web`, `integration` | Packaged run 2 paused/resumed on the same ID; saved states, run-local eligibility, selected trade, original-version replay, keyboard activation and theme recorded in the packaged report. |
| 2.4 | `lint`, `integration`, `docs` | Review the [source review port](issue62-main-review-port.md), this closeout's `git diff origin/main`, focused regression tests and the exact-SHA run. No runtime credentials, dump or temporary test scaffold belongs in the tracked closeout. |

Reproduce verification from repository root on Ubuntu/WSL with Docker
(do not run against an existing volume; real archive trials require the
pinned files described in the runbook):

```bash
openspec validate "reproduce-historical-research-run" --type change
make spec
make docs
make unit
make integration
make web
make build
make lint
gh run view 51793488424 --repo akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab --json headSha,conclusion,url,jobs
```

No general BTCUSDT history outside the pinned 5m quarter, other market
history, or registry-pulled CI image is asserted by this closeout. The
native and packaged trials have separate run IDs and evidence; do not
combine their candidate inputs to infer a single search.
