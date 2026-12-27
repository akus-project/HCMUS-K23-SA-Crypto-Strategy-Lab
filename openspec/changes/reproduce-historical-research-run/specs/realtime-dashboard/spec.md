# Spec Delta

## ADDED Requirements

### Requirement: Terminal exit marker alignment

A selected trade forced closed at the end of the range SHALL show its exit on the matching final candle while preserving the actual close timestamp and execution price in trade details.

#### Scenario: No following candle

- **GIVEN** a final 5m candle opening at 23:55 UTC and its forced exit at midnight
- **WHEN** the trade is selected in the matching historical view
- **THEN** the exit marker appears on the 23:55 candle and the detail shows midnight with the recorded price

#### Scenario: Different context

- **GIVEN** a selected terminal trade
- **WHEN** the chart changes to another symbol or timeframe
- **THEN** no marker for that trade appears in the new context
