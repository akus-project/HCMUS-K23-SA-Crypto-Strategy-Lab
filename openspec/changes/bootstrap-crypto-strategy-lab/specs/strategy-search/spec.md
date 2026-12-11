# Spec Delta

## Purpose

Generate and evaluate candidate strategy combinations within a bounded search run, with
explicit stop conditions and observable progress.

## ADDED Requirements

### Requirement: Candidate generation

The system SHALL generate candidate strategy combinations from registered strategies and
their parameter sets, with at least two strategies per candidate, and SHALL NOT generate
duplicate candidates within a run. A search with fewer than two eligible strategies
SHALL be rejected.

#### Scenario: Combination set

- **WHEN** a search run includes MA, RSI, Bollinger, and support/resistance
- **THEN** the run can generate two-strategy and multi-strategy combinations from that set

#### Scenario: Insufficient strategy set

- **WHEN** a search run has fewer than two eligible strategies
- **THEN** the run is rejected rather than generating a one-strategy candidate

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

#### Scenario: Time limit while skipping a duplicate

- **GIVEN** a run has already tested a candidate and has a maximum duration
- **WHEN** that candidate reappears at or after the deadline
- **THEN** the run stops for the duration limit without retesting the candidate

#### Scenario: No improvement limit

- **WHEN** the configured number of consecutive tested candidates fails to improve the best result
- **THEN** the run stops and reports no improvement as its reason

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

#### Scenario: Pause with a candidate already claimed

- **GIVEN** a running search has a claimed candidate
- **WHEN** a client requests a pause
- **THEN** the run reports `pausing` and starts no new claims for that run
- **AND** the claimed candidate may finish and record its result while its claim is valid
- **AND** the run reports `paused` after its last claim finishes or expires, unless the run has already reached a stop condition

#### Scenario: Recover a search after a worker restart

- **GIVEN** a worker stopped before committing a candidate result
- **WHEN** its claim expires
- **THEN** a running search can retry that candidate within its retry limit, and a paused search holds it until resume
- **AND** an expired claim cannot commit an experiment or advance progress
- **AND** committed candidates, stop-condition progress, and the run seed survive the restart

#### Scenario: Keep stop progress across a pause

- **WHEN** a paused search resumes
- **THEN** the candidate count, consecutive non-improvement count, and elapsed active time are retained
- **AND** time spent fully paused is excluded from the duration limit

#### Scenario: Inspect completed search results

- **WHEN** a client reads a search with a completed candidate
- **THEN** the search identifies that candidate's experiment, and the experiment API returns the stored strategy version, parameters, dataset range and hash, seed, engine version, and code revision

### Requirement: Candidate failure isolation

A failed candidate SHALL be recorded and SHALL NOT stop the run unless the failure
prevents further progress.

#### Scenario: One candidate fails

- **WHEN** one candidate fails during evaluation
- **THEN** the run records the failure, increments the failure count, and continues to the next candidate

### Requirement: Fair job scheduling

The system SHALL dispatch available job classes in round-robin order, allowing each
nonempty class a dispatch opportunity within one cycle when execution capacity becomes
available. An orchestrator waiting for candidate results SHALL NOT hold an execution
slot.

#### Scenario: Search cannot starve other jobs

- **GIVEN** search candidates and other eligible jobs are waiting
- **WHEN** execution capacity becomes available over a full scheduling cycle
- **THEN** each nonempty job class receives a dispatch opportunity and a waiting search orchestrator consumes no execution slot

### Requirement: Replaceable search method

The system SHALL allow a new search method to be added without changing backtesting,
evaluation, or leaderboard behavior.

#### Scenario: New search method

- **WHEN** a new search method is registered
- **THEN** it produces candidates that existing backtesting and ranking accept unchanged
