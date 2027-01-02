# research-admission Specification

## Purpose
Ensures repeated researcher commands cannot duplicate accepted search work and one researcher cannot indefinitely exhaust shared finite capacity.
## Requirements
### Requirement: Durable owner-scoped search acceptance

A state-changing search submission with an idempotency key SHALL associate one owner, command, canonical payload and accepted run in the same durable acceptance boundary. An identical retry SHALL return the original accepted identity/status without extra work. The same owner's key with different payload SHALL conflict; a different owner's key space SHALL remain independent. Key validity and receipt expiry SHALL be bounded and stated before enablement.

#### Scenario: Concurrent identical submissions
- **GIVEN** two simultaneous identical submissions from one owner with the same key
- **WHEN** both receive responses, including after an acceptance timeout
- **THEN** at most one run/job exists and both successful responses identify the same accepted run

#### Scenario: Collision or failed commit
- **GIVEN** an existing receipt for a different payload or a submission whose acceptance fails before commit
- **WHEN** the owner retries the key
- **THEN** a changed payload conflicts; a failed acceptance leaves neither a receipt nor an accepted job

#### Scenario: Expired receipt
- **GIVEN** a prior receipt has reached its published retention limit
- **WHEN** the owner retries its key
- **THEN** the documented post-expiry response is returned and the old run is not silently rebound

### Requirement: Bounded fair admission

New research submissions, expensive reads, active/outstanding work and WebSocket resource requests SHALL obey separately approved per-owner ceilings plus global ceilings. Limits SHALL reject before expensive work, report retry guidance when temporary, and SHALL NOT silently drop accepted jobs. Under sustained contention, an admitted owner with ready work SHALL not starve indefinitely behind another owner's work.

#### Scenario: Noisy owner
- **GIVEN** one owner fills their allocated work and a second owner has ready admitted work
- **WHEN** capacity becomes available
- **THEN** the second owner receives execution opportunity while global and per-owner ceilings remain enforced

#### Scenario: Limit or unavailable admission
- **GIVEN** the owner's quota is exhausted or durable admission is unavailable
- **WHEN** a new submission arrives
- **THEN** it is rejected with a bounded retry or unavailable response and no accepted work is lost

