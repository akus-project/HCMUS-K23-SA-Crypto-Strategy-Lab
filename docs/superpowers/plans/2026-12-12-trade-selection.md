# #12 / 3.3 partial: selected stored trade

Source: `46073c450ec31bb8de7c1fa96ed54c6fded769c0`.
Spec: `openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md`
Trade contract: `GET /api/experiments/{id}/trades`, ordered by stored `seq`;
`Trade` has side, entry/exit time and price, quantity, pnl, fees and exit reason.
Context comes from `GET /api/experiments/{id}` inputs, not from a trade row.
Approval: `docs/design/approvals.md`, narrow 2026-12-12 entry and linked PNGs.

## Reuse and choice

- Reuse `web/src/components/Discovery.tsx` detail request, table and button
  styles; `web/src/App.tsx` owns selection shared by views; reuse
  `web/src/components/ChartPanel.tsx` loaded-candle state and series lifecycle.
- Choose the existing Lightweight Charts series-marker API, at exact loaded
  candle open times, never a CSS approximation or nearest-bar substitution.
  Reject overlay SVG coordinates: scaling, pan and changing history move bars.
  For `end_of_data`, the engine stores the final candle's *close* timestamp:
  map to its exact preceding open only when `exit_time` equals that candle
  open plus the selected timeframe; otherwise withhold the exit marker.
- No backend changes, schema, dependencies, backend API additions or indicator
  overlays. The existing read-only web proxy allowlist must admit the already
  implemented `/api/experiments/{id}/trades` endpoint (GET only).
  No stale response can replace the selected experiment's trades. Empty/error
  states have no selectable trade. Replacing the experiment invalidates the
  earlier trade selection. Clear only removes trade selection, not chart state.
- New files: this plan, approved preview PNGs. Existing UI tests and styles
  receive the smallest necessary edits; the web proxy receives a single
  allowlist extension; no replaced/deleted production files.

## Execution (TDD)

1. Add Discovery tests for ordered stored rows, keyboard selection and
   View on Realtime; empty/error responses, switching experiment and late
   failed responses. Run the targeted test and observe feature-specific RED.
   Fetch details and trades together with one cancellation boundary; clear
   old selection immediately on switch/error. Run targeted GREEN.
2. Add App/chart tests for matching symbol **and** timeframe, exact entry/exit
   loaded candle timestamps, missing history (withheld), context change,
   error, Clear, and four independent contexts. Observe RED, then connect
   selection to the chart's existing series using the marker API. Run GREEN.
3. Run all frontend tests, lint, typecheck, build, and local OpenSpec/docs
   checks; verify the flow in a browser against a disposable test-owned
   database/API/Vite stack with seeded, persisted experiment trades. Record
   exact commands and results in the PR and issue; compare to approved PNGs.
   Self-review scoped diff and remove temporary artifacts. Only mark task
   3.3 complete if *all* other required overlays and Actions gates pass;
   otherwise keep three trackers unchecked.

Review focus: stale selection on request failures, aborted late responses,
timezone/exit timestamp semantics, missing history, marker cleanup, context
isolation, keyboard access, and whether actual stored trades are used.

## Local runtime evidence (separate from UI approval)

- In an isolated `csl-trade12-implement` Compose project with disposable
  PostgreSQL credentials, the production web server proxied persisted trades
  from the existing FastAPI endpoint. Test-only SQL seeded two experiments,
  actual trade rows, and candle history. The browser clock was fixed at
  2026-04-01 00:00 UTC so the selected candles fell within the existing
  24-hour history window; this is not a claim about live Binance data.
- A local headless Chrome run at 1440×1000 exercised the stored trade row
  (keyboard Enter/focus), **View on Realtime**, readable full Entry and Exit
  labels with execution prices on the matching BTCUSDT 5m chart, mismatch to
  15m, **Clear**, all four independent contexts, a trade outside loaded
  history, switching experiments/context, and a deliberately failed trades
  read. Missing-history copy fit in its chart card; other chart contexts retained
  their layout; all assertions passed with no uncaught page errors. Captures:
  [stored trade](../../design/screenshots/v0.2/22-runtime-selected-trade.png),
  [matching chart](../../design/screenshots/v0.2/23-runtime-matching-markers.png),
  [missing history](../../design/screenshots/v0.2/24-runtime-missing-history.png).
- The controlled failure came from request interception of the trades GET;
  successful reads, candles, experiment details, and leaderboard data came
  from the test-owned API and database. Screenshots show seeded fixtures,
  not production or real customer data.
- Fresh local frontend verification: `npm run lint`, `npm run format:check`,
  `npm run typecheck`, `npm test` (47/47), and `npm run build` all passed.
  `openspec validate bootstrap-crypto-strategy-lab --type change` and the
  isolated Docker docs-link check passed (80 Markdown files).
- `make web` was attempted twice in the isolated Compose project. Each image
  build ran lint, formatting, typecheck, and passed 46/47 web tests, but one
  existing server-suite wall-clock assertion failed
  once each at 7.274s and 7.609s against a 7s ceiling. The first assertion
  passed alone (5.94s). No test was altered; see the required Actions checks
  for the authoritative Ubuntu runner result.
