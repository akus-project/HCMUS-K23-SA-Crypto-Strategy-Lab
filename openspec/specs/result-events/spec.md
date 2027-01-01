# result-events Specification

## Purpose

Record accepted result identities and projection intent durably so ranking can be rebuilt independently without losing completed experiments.

## Requirements

### Requirement: Atomic accepted-result event

Each successful accepted indexed result SHALL commit its experiment, trades, metrics, progress, unique context source revision and exactly one durable versioned result pointer together. A failed, incomplete or discarded candidate SHALL NOT produce a committed result event. A retried completion of the same logical result SHALL NOT create another experiment, revision or event.

#### Scenario: Rollback before commit

- **GIVEN** a candidate whose result write fails before the transaction commits
- **WHEN** its lease is reclaimed and the candidate completes successfully
- **THEN** one experiment and one corresponding event are visible, with no partial result from the failed attempt

#### Scenario: Duplicate completion

- **GIVEN** a result has already committed for one run/index
- **WHEN** an old worker attempts to complete the same index
- **THEN** experiment, progress, context revision and event counts remain unchanged

### Requirement: Versioned result pointer

A committed result event SHALL identify its event type/schema version, event ID, run/index, experiment, context/revision and occurrence time; it SHALL NOT contain trade arrays, source payloads or secrets. An unknown version SHALL NOT be silently interpreted as the supported version.

#### Scenario: Unknown event version

- **GIVEN** an event with an unsupported schema version
- **WHEN** a projection attempts to consume it
- **THEN** that event is reported as unsupported without mutating ranking for its context
