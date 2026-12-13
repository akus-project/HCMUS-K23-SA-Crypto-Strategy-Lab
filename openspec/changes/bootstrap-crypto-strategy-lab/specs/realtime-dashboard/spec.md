# Spec Delta

## Purpose

Let a user view and compare up to four live charts for supported symbols and timeframes,
with indicators and strategy signals overlaid.

## ADDED Requirements

### Requirement: Workspace navigation and context disclosure

The system SHALL provide keyboard-accessible navigation between available workspaces
and disclose each chart's independent market context. Inspecting or closing context
details SHALL NOT reset chart selections or the selected historical experiment.

#### Scenario: Find an available workspace

- **GIVEN** a workspace is open
- **WHEN** the user opens workspace commands and filters by a workspace name
- **THEN** matching available destinations are shown, or an explicit empty result is shown
- **AND** selecting a destination changes the workspace without a page reload

#### Scenario: Inspect independent contexts

- **GIVEN** the four charts have different symbol or timeframe selections
- **WHEN** the user opens context details
- **THEN** all four actual selections are disclosed without changing any chart
- **AND** dismissing the disclosure returns keyboard focus to its trigger

#### Scenario: Close the context inspector

- **GIVEN** the context inspector is open
- **WHEN** the user closes it or presses Escape within it
- **THEN** the inspector is hidden and keyboard focus returns to its trigger
- **AND** chart selections and the selected historical experiment are preserved

### Requirement: Four independent charts

The system SHALL display up to four charts at the same time, and each chart SHALL have an
independent symbol and timeframe selection.

#### Scenario: Four different timeframes

- **WHEN** the user sets the four charts to 5m, 15m, 1h, and 4h
- **THEN** each chart displays candles for its own timeframe

#### Scenario: One chart changes

- **WHEN** the user changes the first chart from 5m to 1h
- **THEN** only the first chart reloads and the other three keep their current timeframe and data

### Requirement: Live chart updates

The system SHALL update a chart from live market events without a full page reload.

#### Scenario: New candle arrives

- **WHEN** a new candle closes for a chart's symbol and timeframe
- **THEN** the chart appends the candle and updates the latest price without reloading the page

### Requirement: Chart overlays

The system SHALL render the selected indicators and strategy results on a chart, including
moving averages, Bollinger Bands, support and resistance zones, buy and sell signals, and
entry and exit markers.

#### Scenario: Strategy selected

- **WHEN** the user selects a strategy result for a chart's symbol and timeframe
- **THEN** the chart renders that result's indicators, signals, entries, and exits

#### Scenario: Context mismatch

- **WHEN** the selected strategy result belongs to a different symbol or timeframe
- **THEN** the system does not render its signals on the current chart

### Requirement: Volume display

The system SHALL display traded volume for each chart's symbol and timeframe, aligned with
the chart's candles.

#### Scenario: Volume aligns with candles

- **WHEN** a chart renders a candle series
- **THEN** the volume series uses the same open times and is visible in the same chart

#### Scenario: Volume unavailable

- **WHEN** volume data is missing for a candle
- **THEN** the chart shows the candle without inventing a volume value and marks the gap

### Requirement: Trade selection

Selecting a trade in the trade table SHALL highlight that trade's entry and exit on the
matching chart, and SHALL NOT highlight a trade from another symbol or timeframe.

#### Scenario: Select a trade

- **WHEN** the user selects a trade from the trade table
- **THEN** the matching chart highlights its entry and exit markers

#### Scenario: Context mismatch for a trade

- **WHEN** the selected trade belongs to a different symbol or timeframe
- **THEN** the current chart does not highlight it

### Requirement: Stale data indication

When live data is unavailable, the system SHALL keep the last known candles visible and
SHALL display a visible stale indicator, and SHALL NOT present stale data as live.

#### Scenario: Stream disconnected

- **WHEN** the market stream for a chart disconnects
- **THEN** the chart keeps the last candle and shows a stale indicator until updates resume

#### Scenario: Updates resume

- **WHEN** live updates resume after a disconnect
- **THEN** the stale indicator clears and the chart catches up to the current candle

### Requirement: Chart error state

When a chart cannot load its requested symbol or timeframe, the system SHALL show an error
state instead of an empty or misleading chart.

#### Scenario: Invalid chart request

- **WHEN** a chart is assigned an unsupported symbol or timeframe
- **THEN** the chart shows an error message identifying the request and does not display unrelated data
