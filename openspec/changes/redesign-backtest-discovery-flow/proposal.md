# Proposal: Redesign Backtest & Discovery into a Connected 3-Workspace Flow

## Why

The frontend currently splits one continuous research workflow across three disconnected views:

- `#discovery/build` creates strategy definitions, runs single backtests, and launches batch search runs, but shows no price chart or trade table and forces users to switch tabs to inspect results.
- `#discovery` (Leaderboard & Runs in range) compares past experiments, but shows no inline price chart inside experiment details.
- `#backtest` renders a candlestick chart, trade markers, metrics, and trades in place, but only accepts pre-saved definitions and cannot create strategies or run batch searches.

## What Changes

1. **Unify strategy building, single backtests, and batch search in `#backtest`:**
   - Support choosing a built-in strategy with editable parameters (and optional saving) or a saved strategy definition.
   - Support switching between **Single backtest** and **Batch search** modes in place.
   - Display metrics, a candlestick price chart with entry/exit markers, and the trade table in place for both single runs and selected batch-search results.
2. **Streamline `#discovery` into History & Leaderboard:**
   - Remove the duplicate `Build & run` tab and delete `BuildRunWorkbench.tsx`.
   - Redirect `#discovery/build` to `#backtest`.
   - Add the shared candlestick price chart with trade markers inside Experiment details, plus a **Load in Backtest** action that opens `#backtest` pre-populated with that experiment's context and strategy.

## Out of Scope

- Backend API changes, new endpoints, or schema migrations.
- Changes to `#realtime` or `#news` workspaces.
- GitHub issue creation, commits, pull requests, or dependency upgrades.

## Verification

- `openspec validate "redesign-backtest-discovery-flow" --type change`
- `make web` / `npm run lint`, `npm run format:check`, `npm run typecheck`, `npm test`, and `npm run build` in `web/` (matching the `web` job in `.github/workflows/analyze-code.yml`).
