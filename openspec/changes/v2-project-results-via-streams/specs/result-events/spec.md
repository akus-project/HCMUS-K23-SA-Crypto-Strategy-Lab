# Spec Delta

## ADDED Requirements

### Requirement: Recoverable result delivery

Committed result events SHALL be deliverable at least once to an independent ranking consumer; duplicate or out-of-order delivery SHALL NOT create duplicate ranked effects or regress a context revision. Broker unavailability or lost retained messages SHALL NOT erase committed experiments or projection intent. Event relay and consumer retries SHALL be bounded; an unsupported event SHALL be reported with its identity and SHALL NOT block unrelated contexts.

#### Scenario: Publish gap

- **GIVEN** a result and event committed before delivery
- **WHEN** delivery crashes before or after broker acknowledgment but before marking the event delivered
- **THEN** retry or reconciliation eventually reaches the committed context revision with one ranking effect

#### Scenario: Broker loss and unknown version

- **GIVEN** the broker loses retained messages and one event has an unsupported version
- **WHEN** delivery resumes and revisions are reconciled
- **THEN** supported contexts rebuild from committed experiments without rerunning them, while the unsupported identity is reported and unrelated contexts continue

#### Scenario: Database unavailable

- **GIVEN** the ranking database is unavailable
- **WHEN** a consumer receives a result event
- **THEN** it reports unavailable health, does not acknowledge an uncommitted projection and retries after restoration
