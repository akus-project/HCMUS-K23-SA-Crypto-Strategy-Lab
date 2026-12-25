# Design: Redesign Backtest & Discovery into a Connected 3-Workspace Flow

## UI Approval Departure Note

Per explicit user instruction (*"Ignore the figma mockup, apply the Recommended Redesign... update openspec files where needed"*), frontend implementation proceeds without a Figma mockup approval record in `docs/design/approvals.md`. Existing design tokens in `web/src/style.css` (`--surface`, `--border`, `--muted`, etc.) and existing Lightweight Charts theming (`useDocumentTheme`) are reused directly.

## Reuse Inventory

- `web/src/components/Backtest.tsx` — existing single-backtest form, metric tiles, Lightweight Charts candlestick + marker rendering, and trades table.
- `web/src/components/Discovery.tsx` — existing leaderboard, runs-in-range table, WebSocket live updates, experiment details, and trace/trade handoff to `#realtime`.
- `web/src/components/BuildRunWorkbench.tsx` — source of built-in strategy catalog loading (`/api/strategies`), parameter schema defaults/parsing, definition creation (`POST /api/strategy-definitions`), and batch search lifecycle (`POST /api/search-runs`, polling, pause/resume) before deletion.
- `web/src/App.tsx` — hash routing (`workspaceFromHash`, `navigateTo`) and cross-workspace state.
- `web/src/lib/theme.ts` — `useDocumentTheme` hook for light/dark chart synchronization.
- `web/src/market/marketData.ts` — `normalizeCandle`, `Candle`, `StoredTrade` types.
- `web/src/style.css` — existing `.backtest-*`, `.metric-tile`, `.experiment-details`, `.leaderboard-*`, and `.discovery-*` styles.

## Chosen Approach vs. Rejected Alternative

- **Chosen:** Extract a reusable `ExperimentChart` component (`web/src/components/ExperimentChart.tsx`) for Lightweight Charts candlestick + entry/exit marker rendering, consolidate strategy building + single backtest + batch search into `Backtest.tsx`, streamline `Discovery.tsx` to Leaderboard + Runs in range with inline `ExperimentChart` and a "Load in Backtest" handoff (`BacktestPreset` in `App.tsx`), and delete `BuildRunWorkbench.tsx`.
- **Rejected:** Keeping `BuildRunWorkbench.tsx` inside `#discovery` while duplicating chart rendering in both `Discovery.tsx` and `Backtest.tsx`. That would preserve the three-way split and duplicate Lightweight Charts lifecycle code.

## File Changes

- **Added:** `web/src/components/ExperimentChart.tsx` — shared Lightweight Charts candlestick + trade marker component so both `Backtest` and `Discovery` render identical charts without duplicating chart lifecycle or theme code.
- **Modified:** `web/src/components/Backtest.tsx`, `web/src/components/Discovery.tsx`, `web/src/App.tsx`, `web/src/style.css`, `web/src/components/Backtest.test.tsx`, `web/src/components/Discovery.test.tsx`, `web/src/App.test.tsx`.
- **Deleted:** `web/src/components/BuildRunWorkbench.tsx` and dead `.workbench-*` CSS rules in `web/src/style.css`.
- **New dependencies / backend API surface:** None.

## Graceful Degradation for Existing API & Test Contracts

- `Backtest.tsx` fetches `/api/strategies` and `/api/strategy-definitions` via `Promise.allSettled`; if `/api/strategies` fails or is unstubbed in a test, saved definitions remain usable.
- `Discovery.tsx` fetches `/api/candles` for Experiment details via `Promise.allSettled`; if candle loading fails, experiment metadata and stored trades remain visible and interactive.
