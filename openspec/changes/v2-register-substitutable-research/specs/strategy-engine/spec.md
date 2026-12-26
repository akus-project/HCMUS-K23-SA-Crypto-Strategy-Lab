# Spec Delta

## ADDED Requirements

### Requirement: Declared indicator inputs

A registered strategy SHALL declare and validate any indicator inputs it requires before evaluation. An unknown key, invalid parameter or invalid warmup SHALL reject a new run before an experiment is committed; strategies requiring no precomputed indicator SHALL remain valid.

#### Scenario: MACD through the strategy contract

- **GIVEN** a registered MACD strategy with validated indicator inputs and a fixed candle history
- **WHEN** it is backtested and included in a composite search
- **THEN** its prefix signals and resulting trades match the fixed expected results, and existing strategies remain selectable

#### Scenario: Unknown indicator

- **GIVEN** a requested strategy declares an unsupported indicator key
- **WHEN** the run is submitted
- **THEN** it is rejected without recording an experiment or substituting another indicator
