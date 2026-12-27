# Spec Delta

## ADDED Requirements

### Requirement: Repeatable local history preparation

An operator SHALL be able to populate an isolated empty research workspace with the full pinned BTCUSDT 5m interval and repeat preparation without duplicate candles or changes to unrelated data. Failed validation MUST leave the stored interval unchanged.

#### Scenario: Prepare the reference interval twice

- **GIVEN** the verified January through March 2026 source and an empty research workspace
- **WHEN** the operator prepares the same data twice
- **THEN** each read returns exactly 25,920 final candles in ascending order between January 1 00:00 and March 31 23:55 UTC inclusive with the same content identity

#### Scenario: Reject incomplete or conflicting data

- **GIVEN** a missing, duplicated, altered, non-final or conflicting candle or an unavailable input
- **WHEN** preparation is requested
- **THEN** the operator receives a failure identifying the input problem and no partial range is published
