# Spec Delta

## Purpose

Generate and evaluate candidate strategy combinations within a bounded search run, with
explicit stop conditions and observable progress.

## ADDED Requirements

### Requirement: Candidate generation

The system SHALL generate candidate strategy combinations from registered strategies and
their parameter sets, and SHALL NOT generate duplicate candidates within a run.

#### Scenario: Combination set

- **WHEN** a search run includes MA, RSI, Bollinger, and support/resistance
- **THEN** the run can generate two-strategy and multi-strategy combinations from that set

#### Scenario: Duplicate candidate

- **WHEN** the generator produces a candidate already tested in the run
- **THEN** the system skips it and does not count it twice

### Requirement: Random search

The system SHALL provide a random search method that selects candidates from the eligible
space using a recorded seed.

#### Scenario: Same seed

- **WHEN** two random search runs use the same seed and eligible space
- **THEN** they generate the same candidate sequence

#### Scenario: Different seed

- **WHEN** two random search runs use different seeds
- **THEN** they may generate different candidate sequences

### Requirement: Bounded run

Every search run SHALL have at least one explicit stop condition: maximum candidates,
maximum duration, or no improvement after a configured number of iterations. The system
SHALL NOT run a search without a stop condition.

#### Scenario: Candidate limit

- **WHEN** a run reaches its configured maximum candidates
- **THEN** the run stops and reports a completed state

#### Scenario: Time limit

- **WHEN** a run reaches its configured maximum duration
- **THEN** the run stops and reports a completed state

#### Scenario: No stop condition

- **WHEN** a run is requested without any stop condition
- **THEN** the system rejects the request with a clear error

### Requirement: Progress reporting

The system SHALL report the run state, candidates tested, current candidate, and failure
count while a search run is active.

#### Scenario: During a run

- **WHEN** a search run has tested at least one candidate
- **THEN** observers can read the tested count, current candidate, and running state

#### Scenario: Completion

- **WHEN** a search run stops
- **THEN** observers can read the final state and total candidates tested

### Requirement: Pause and resume

The system SHALL allow an active search run to pause and later resume without retesting
previously completed candidates or losing its stop-condition progress.

#### Scenario: Pause and resume

- **WHEN** a run is paused after testing N candidates and then resumed
- **THEN** it continues from the next untested candidate and does not repeat the first N

### Requirement: Candidate failure isolation

A failed candidate SHALL be recorded and SHALL NOT stop the run unless the failure
prevents further progress.

#### Scenario: One candidate fails

- **WHEN** one candidate fails during evaluation
- **THEN** the run records the failure, increments the failure count, and continues to the next candidate

### Requirement: Replaceable search method

The system SHALL allow a new search method to be added without changing backtesting,
evaluation, or leaderboard behavior.

#### Scenario: New search method

- **WHEN** a new search method is registered
- **THEN** it produces candidates that existing backtesting and ranking accept unchanged
