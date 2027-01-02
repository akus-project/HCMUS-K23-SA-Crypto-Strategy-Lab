# backtesting Specification

## Purpose
Evaluate a strategy definition over historical market data with a deterministic execution
model and produce comparable, reproducible performance metrics.

## Requirements

### Requirement: Historical simulation

The system SHALL simulate trades for a strategy definition over a requested symbol,
timeframe, and closed date range using historical candles.

#### Scenario: Deterministic fixture

- **WHEN** a strategy with known signals is backtested on a fixed candle set
- **THEN** the system produces the expected entries, exits, and trade results

#### Scenario: Invalid range

- **WHEN** the requested date range has insufficient candles or is invalid
- **THEN** the system rejects the backtest before simulation and creates no experiment record

### Requirement: Single-position long and short

The system SHALL allow at most one open position at a time and SHALL support both long and
short positions. A reversal signal SHALL close the current position and open the opposite
position.

#### Scenario: Long to short

- **WHEN** a long position is open and a SELL signal occurs
- **THEN** the system closes the long and opens a short at the next execution price

#### Scenario: No pyramiding

- **WHEN** a position is already open and another signal in the same direction occurs
- **THEN** the system does not open an additional position

### Requirement: Execution assumptions

The system SHALL apply configurable fees and slippage to every entry and exit and SHALL
execute a signal at the next candle open after the signal candle closes.

#### Scenario: Fees applied

- **WHEN** a trade enters and exits
- **THEN** the result includes the configured fees and slippage for both sides

#### Scenario: No same-candle entry

- **WHEN** a signal is generated from a candle close
- **THEN** the entry or exit executes at the next candle open, not at the signal candle's close

### Requirement: End-of-data position closure

The system SHALL close any open position at the final candle close, applying the configured
exit slippage and fee. The closure SHALL be included in closed-trade metrics and SHALL
increment the closed-trade count.

#### Scenario: Open position at end of dataset

- **GIVEN** a position remains open when the final candle closes
- **WHEN** the backtest completes
- **THEN** the system closes it at the final candle close after exit slippage, applies the exit fee, records a closed trade, and includes it in net profit or loss, win rate, and trade count

### Requirement: Performance metrics

The system SHALL compute total return, net profit or loss in quote currency, win rate,
maximum drawdown, trade count, profit factor, and Sharpe ratio for every completed
backtest.

#### Scenario: Metric computation

- **WHEN** a backtest completes with a known trade list
- **THEN** the system returns every required metric with values derived from that trade list

#### Scenario: Net profit

- **WHEN** a backtest completes with a known trade list
- **THEN** net profit equals the sum of closed-trade profits after fees and slippage

#### Scenario: No trades

- **WHEN** a strategy produces no trades
- **THEN** the system returns zero trade count and defined empty-result values without failing

### Requirement: Reproducible experiments

Every experiment SHALL record the symbol, timeframe, date range, dataset version or
content hash, strategy version, parameters, fees, slippage, seed, engine version, and code
revision. Re-running the same inputs SHALL produce identical metrics.

#### Scenario: Identical rerun

- **WHEN** the same experiment inputs are run twice
- **THEN** both runs produce identical trades and metrics

#### Scenario: Changed input

- **WHEN** a parameter or date range changes
- **THEN** the system creates a separate experiment record and does not overwrite the previous result

#### Scenario: Dataset changed

- **WHEN** the stored candles for the same date range change
- **THEN** the system records a different dataset hash and does not reuse the previous experiment result

### Requirement: Evaluation separation

Performance metrics SHALL depend only on the simulated trade list and the configured
evaluation rules, not on which strategy produced the trades.

#### Scenario: Same trades, same metrics

- **WHEN** two different strategies produce the same trade list
- **THEN** both experiments receive the same performance metrics

### Requirement: Sentiment-dependent replay identity

An accepted experiment using historical sentiment SHALL record decision time/window, immutable selected-input hash, model and mapping versions and the classification availability used at those decisions. A later article, classification or model version SHALL NOT silently change an existing experiment or its replay inputs.

#### Scenario: Late classification does not rebind

- **GIVEN** a completed sentiment-dependent experiment and an article classified after one of its decisions
- **WHEN** the experiment is retrieved or replayed from its recorded inputs
- **THEN** the original trade/metric result and snapshot identity remain unchanged, and any run with newly available input has a distinct identity
