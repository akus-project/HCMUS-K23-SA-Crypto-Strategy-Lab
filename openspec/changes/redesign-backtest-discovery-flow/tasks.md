# Tasks: Redesign Backtest & Discovery into a Connected 3-Workspace Flow

- [x] 1.1 Create and validate OpenSpec change `redesign-backtest-discovery-flow` (`openspec validate "redesign-backtest-discovery-flow" --type change`).
- [ ] 2.1 Extract reusable `ExperimentChart` component (`web/src/components/ExperimentChart.tsx`) for Lightweight Charts candlestick + trade marker rendering (verified by `web` job: `npm run typecheck && npm test`).
- [ ] 3.1 Upgrade `web/src/components/Backtest.tsx` to support built-in strategy configuration, single backtests, batch search runs with inline ranked results, and `BacktestPreset` pre-population (verified by `web` job: `npm run typecheck && npm test`).
- [ ] 4.1 Streamline `web/src/components/Discovery.tsx` to `Leaderboard` + `Runs in range`, add inline `ExperimentChart` and **Load in Backtest** action in Experiment details, and delete `web/src/components/BuildRunWorkbench.tsx` (verified by `web` job: `npm run typecheck && npm test`).
- [ ] 5.1 Wire `#discovery/build` redirect and `BacktestPreset` handoff in `web/src/App.tsx`, and update/clean up styles in `web/src/style.css` (verified by `web` job: `npm run lint && npm run build`).
- [ ] 6.1 Update and expand unit/component tests in `Backtest.test.tsx`, `Discovery.test.tsx`, and `App.test.tsx`, and remove dead `BuildRunWorkbench` code/styles (verified by `web` job: `npm run lint && npm run format:check && npm run typecheck && npm test && npm run build`).
