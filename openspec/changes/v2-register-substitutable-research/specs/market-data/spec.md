# Spec Delta

## ADDED Requirements

### Requirement: Recorded-format source parity

A second recorded market payload format SHALL normalize to the same final candle keys, OHLCV values and content hash as an equivalent supported source, without changing historical backtest or chart semantics. Invalid timestamp units, OHLC values or finality SHALL be rejected rather than stored as closed candles.

#### Scenario: Equivalent recorded payload

- **GIVEN** two equivalent recorded payloads with nullable volume and an open-to-final revision
- **WHEN** each is normalized
- **THEN** both yield the same unique final keys, final content hash and downstream backtest inputs

#### Scenario: Invalid final candle

- **GIVEN** a recorded payload with unsupported timestamp units or contradictory finality
- **WHEN** it is normalized
- **THEN** it is rejected and no final candle is stored for that payload
