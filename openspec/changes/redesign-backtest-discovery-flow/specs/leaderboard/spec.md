## ADDED Requirements

### Requirement: History-focused Discovery with inline chart and Backtest handoff

The Discovery workspace SHALL focus on comparing completed experiments (`Leaderboard` and
`Runs in range`) without a duplicate strategy builder tab, SHALL display an inline
candlestick chart with trade markers when inspecting an experiment, and SHALL allow loading
an inspected experiment into the Backtest workspace.

#### Scenario: Redirect legacy build route to Backtest

- **WHEN** a user navigates to `#discovery/build`
- **THEN** the application opens the Backtest workspace instead of a Discovery build tab

#### Scenario: Inspect experiment chart and load in Backtest

- **GIVEN** a user selects an experiment from the Discovery leaderboard
- **WHEN** the experiment details load
- **THEN** the workspace renders the experiment's candlestick chart with entry/exit markers for the selected trade
- **AND** activating **Load in Backtest** opens the Backtest workspace pre-populated with that experiment's symbol, timeframe, date range, and strategy definition
