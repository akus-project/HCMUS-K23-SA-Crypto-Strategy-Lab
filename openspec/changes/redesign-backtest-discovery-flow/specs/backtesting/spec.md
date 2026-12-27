## ADDED Requirements

### Requirement: Unified strategy configuration and execution

The backtest workspace SHALL allow a user to run a single backtest using either a saved
strategy definition or a registered built-in strategy with editable parameters, and SHALL
allow running a bounded batch search across two or more distinct strategy definitions,
inspecting metrics, price candles, and trades in place.

#### Scenario: Run single backtest from a built-in strategy

- **GIVEN** registered built-in strategies are available
- **WHEN** the user selects a built-in strategy, edits its parameters, and runs a single backtest
- **THEN** the system saves the strategy definition, executes the experiment, and displays the resulting metrics, candlestick chart, and trades in place

#### Scenario: Run batch search and inspect a ranked result in place

- **GIVEN** at least two distinct saved strategy definitions and an explicit stop condition are selected in batch search mode
- **WHEN** the user starts a search run and selects a completed ranked result
- **THEN** the workspace displays the search run progress, pause/resume controls, ranked results, and the selected result's metrics, candlestick chart, and trades without switching workspaces
