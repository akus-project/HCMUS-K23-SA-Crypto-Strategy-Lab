# strategy-search Specification

## Purpose
Generate and evaluate candidate strategy combinations within a bounded search run, with
explicit stop conditions and observable progress.

## Requirements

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
space using a recorded seed. A submitted seed SHALL fit in a signed 32-bit integer so
the same value can be recorded in each candidate experiment.

#### Scenario: Seed outside the supported range

- **WHEN** a search is submitted with a seed outside the signed 32-bit range
- **THEN** the system rejects the request with a validation error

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

- **WHEN** a run reaches its configured maximum active duration
- **THEN** the run stops and reports a completed state with reason **max_duration**

#### Scenario: Time limit during a candidate evaluation

- **GIVEN** a candidate has started but has produced no result by the run's duration limit
- **WHEN** the run reaches that limit
- **THEN** the run completes with reason **max_duration**, preserves committed progress, and
  records no experiment or further work for the unfinished candidate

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

#### Scenario: Duration budget is preserved during a pause

- **GIVEN** a run pauses with some of its configured duration still available
- **WHEN** it resumes after a pause longer than that remaining duration
- **THEN** it can evaluate candidates using the same remaining duration it had when it paused

#### Scenario: Pause while a candidate is running

- **WHEN** pause is requested while a candidate evaluation holds a valid lease
- **THEN** the run reports `pause_requested`, commits that candidate's result and progress, and then reports `paused` without scheduling another candidate

#### Scenario: Pause blocks new claims

- **GIVEN** a run is `pause_requested` and an eligible candidate retry is queued
- **WHEN** a worker requests a job claim
- **THEN** no job for that run is claimed

#### Scenario: Expired candidate waits for resume

- **GIVEN** a candidate is running when pause is requested and its worker exits before committing
- **WHEN** the candidate lease expires
- **THEN** the run becomes `paused` without reclaiming the candidate, and the queued retry retains its attempt count and backoff; after resume it remains unclaimable until that backoff expires

#### Scenario: Candidate retry acknowledges pause

- **GIVEN** a candidate is running when pause is requested and its evaluation fails before the lease expires
- **WHEN** the worker schedules a retry within the remaining retry budget
- **THEN** the run becomes `paused`, records active time through the retry, and the retry retains its attempt count and backoff until resume

#### Scenario: Candidate retry budget is exhausted during pause

- **GIVEN** a candidate lease expires while its run is `pause_requested` after its final allowed attempt
- **WHEN** the expired lease is processed
- **THEN** the run and job become failed with the infrastructure-failure stop reason rather than creating another retry

#### Scenario: An expired worker returns after its candidate is reassigned

- **GIVEN** a candidate's lease expires and another worker claims it
- **WHEN** the former worker tries to finish that candidate
- **THEN** its result does not change the run or write an experiment, and the current worker can
  commit the candidate once

#### Scenario: Resume after worker restart

- **GIVEN** a candidate result and next-candidate index are committed before the worker stops
- **WHEN** a new worker resumes the run
- **THEN** the run continues at the stored next index and the completed candidate remains recorded once

#### Scenario: Candle data changed before resume

- **GIVEN** the run records a dataset content hash and candles in its input range are later changed
- **WHEN** a resumed candidate is evaluated
- **THEN** the run fails with `dataset_changed` before an experiment is written under the recorded hash

### Requirement: Candidate failure isolation

A failed candidate SHALL be recorded and SHALL NOT stop the run unless the failure
prevents further progress.

#### Scenario: One candidate fails

- **WHEN** one candidate fails during evaluation
- **THEN** the run records the failure, increments the failure count, and continues to the next candidate

#### Scenario: Infrastructure retries are exhausted

- **WHEN** a job fails infrastructure processing on its third attempt
- **THEN** the job and run become failed, queued work for that run is made non-runnable, and the run exposes its terminal stop reason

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
