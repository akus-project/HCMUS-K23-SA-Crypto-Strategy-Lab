# strategy-engine Specification

## Purpose
Let the system add, configure, and combine trading strategies through a stable contract
without changing the evaluation pipeline.

## Requirements

### Requirement: Strategy contract

Every strategy SHALL accept a market context and return exactly one signal: BUY, SELL, or
HOLD. A strategy SHALL return HOLD when its required inputs are unavailable.

#### Scenario: Deterministic signal

- **WHEN** a strategy receives a context that satisfies its rule
- **THEN** it returns the corresponding BUY, SELL, or HOLD signal

#### Scenario: Missing input

- **WHEN** a strategy's required input is absent or insufficient
- **THEN** it returns HOLD and does not raise an unhandled error

### Requirement: Strategy registration

Adding a strategy SHALL require implementing the strategy contract and registering it, and
SHALL NOT require changes to backtesting, search, leaderboard, or dashboard behavior.

#### Scenario: New strategy available

- **WHEN** a new strategy is registered
- **THEN** it becomes selectable for search and backtesting with its declared parameters

#### Scenario: Existing results unchanged

- **WHEN** the new strategy is registered
- **THEN** existing strategy results and leaderboard entries remain valid

### Requirement: Built-in strategies

The system SHALL provide moving average, RSI, Bollinger Bands, and support/resistance
strategies, each with configurable parameters.

#### Scenario: Each built-in strategy signals

- **WHEN** each built-in strategy is evaluated on a dataset that satisfies its rule
- **THEN** it returns the expected signal

#### Scenario: Parameter change

- **WHEN** a strategy parameter changes
- **THEN** the strategy uses the new parameter value and its signal may change accordingly

### Requirement: Composite strategies

The system SHALL compose two or more strategies into a composite strategy, and the
composite SHALL satisfy the same strategy contract as a single strategy.

#### Scenario: Majority vote

- **WHEN** MA returns BUY, RSI returns BUY, and support/resistance returns HOLD under a majority policy
- **THEN** the composite returns BUY

#### Scenario: No majority

- **WHEN** no signal has a majority under the selected policy
- **THEN** the composite returns HOLD

### Requirement: Weighted combination

The system SHALL support weighted combination where BUY is +1, HOLD is 0, and SELL is -1,
with configurable weights and positive and negative thresholds.

#### Scenario: Positive threshold

- **WHEN** the weighted score is above the positive threshold
- **THEN** the composite returns BUY

#### Scenario: Negative threshold

- **WHEN** the weighted score is below the negative threshold
- **THEN** the composite returns SELL

#### Scenario: Between thresholds

- **WHEN** the weighted score is between the thresholds
- **THEN** the composite returns HOLD

### Requirement: Versioned definitions

Every strategy definition SHALL have an immutable version and parameter set. Changing
parameters SHALL create a new version and SHALL NOT modify an existing version.

#### Scenario: Parameter edit creates a version

- **WHEN** a user changes a strategy's parameters
- **THEN** the system creates a new version and leaves the previous version unchanged

#### Scenario: Old experiment remains reproducible

- **WHEN** an experiment references a previous strategy version
- **THEN** the experiment still resolves that version and its original parameters
