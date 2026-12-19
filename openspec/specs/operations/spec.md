# operations Specification

## Purpose
Provides health and readiness evidence for the local API and workers, correlated operational
logs, measured queue telemetry, and reproducible startup and rollback guidance.

## Requirements

### Requirement: Queue telemetry

The API SHALL expose measured PostgreSQL queue state at `/metrics` in Prometheus text format.
The response SHALL report job counts by fixed job class and state, age of the oldest ready job
by job class, recorded attempts by class and state, terminal execution-duration histograms, and
separate counts for candidate outcome failures and infrastructure/job failures. Metric labels
SHALL use only fixed job classes, states, and outcomes; they SHALL NOT contain request, run, job,
or experiment identifiers. This scope includes only measured PostgreSQL queue/job signals; it
does not claim measurements for other operational signal categories.

#### Scenario: Scrape reports measured queue state

- **GIVEN** PostgreSQL contains queued and terminal jobs for the supported job classes
- **WHEN** a client requests `/metrics`
- **THEN** the response is Prometheus text format with counts, ready-job age, attempts, terminal durations, and separate candidate and infrastructure failure measurements derived from PostgreSQL

#### Scenario: Database errors do not appear as an empty queue

- **GIVEN** the API cannot connect to PostgreSQL
- **WHEN** a client requests `/metrics`
- **THEN** the API returns HTTP 503 and does not return queue metrics with zero values

#### Scenario: Trace activity is measured independently of search activity

- **GIVEN** search jobs and a queued or running trace build exist
- **WHEN** a client requests `/metrics`
- **THEN** the response reports their measured counts and recorded attempts under their respective fixed job classes without changing search state

#### Scenario: Trace retry backoff is not ready work

- **GIVEN** a trace build is queued for retry at a future time
- **WHEN** a client requests `/metrics` before that time
- **THEN** the job contributes to queued depth and recorded attempts but not oldest ready-job age
- **AND** once due, its ready-job age uses its original creation time

#### Scenario: Trace terminal outcomes preserve failure categories

- **GIVEN** retained trace builds include available results, handled unavailable results, and terminal worker failures
- **WHEN** a client requests `/metrics`
- **THEN** available and handled unavailable results count as succeeded jobs, worker failures count as infrastructure/job failures, and none count as candidate evaluation failures
- **AND** terminal execution durations with both timestamps contribute to cumulative histograms for success or infrastructure failure

#### Scenario: Preflight rejection does not invent execution time

- **GIVEN** a trace request is recorded as unavailable because it exceeds the trace limit without executing a worker
- **WHEN** a client requests `/metrics`
- **THEN** its retained succeeded state is counted but it contributes no execution duration, even if its reused record contains timestamps from an earlier generation

#### Scenario: Trace metrics describe retained records rather than lifetime totals

- **GIVEN** a terminal trace build is requested again and its retained record starts a new generation
- **WHEN** a client requests `/metrics`
- **THEN** the response reflects the record's new state and recorded attempts instead of retaining its previous terminal observation
- **AND** execution duration measures the final recorded attempt, not elapsed time across retries

#### Scenario: Deferred signals are not reported as measurements

- **GIVEN** no separately approved ownership and exposition design exists for non-queue operational signals
- **WHEN** a client requests `/metrics`
- **THEN** the response reports the measured queue/job metrics only and does not claim values for candle ingestion, reconnects, gaps, experiment duration, news or sentiment outcomes, or WebSocket clients

### Requirement: Operational log correlation

Operational logs SHALL include the request identifier for API requests, the job identifier for
worker job processing, and both job and experiment identifiers when a candidate experiment is
completed.

#### Scenario: Candidate completion connects the job and experiment

- **GIVEN** a worker completes a candidate evaluation and persists its experiment
- **WHEN** the worker emits the candidate completion event
- **THEN** the structured log contains the corresponding job and experiment identifiers

### Requirement: Worker-owned liveness and readiness

Worker health probes SHALL obtain their response from the running worker. A missing, stopped,
or unresponsive worker SHALL fail both probes within a 2-second communication timeout,
regardless of whether an independent database connection would succeed.

Readiness SHALL require completed initialization, a valid current lease when processing a job,
and successful worker-owned database evidence no older than 20 seconds. A dispatch/database
phase lasting more than 20 seconds without completing SHALL fail readiness even if another
worker task renews a lease. Legitimate CPU execution SHALL NOT count as a stalled database
phase. Busy workers with fresh evidence SHALL remain ready.

#### Scenario: Idle worker owns its readiness response

- **GIVEN** a running worker has initialized and is successfully polling its queue
- **WHEN** its liveness and readiness probes run
- **THEN** both succeed even when there is no job to execute

#### Scenario: Worker stall is not hidden by database connectivity

- **GIVEN** the worker process is stopped while PostgreSQL still answers queries
- **WHEN** either worker probe runs
- **THEN** it fails within the communication timeout rather than substituting a database check

#### Scenario: Database stall differs from event-loop stall

- **GIVEN** the event loop responds but dispatch/database work has stalled for more than 20 seconds
- **WHEN** worker probes run
- **THEN** liveness succeeds and readiness fails
- **AND** readiness can recover after successful dispatch/database operations resume

#### Scenario: Long computation preserves operational health

- **GIVEN** a worker supervises legitimate CPU work and maintains fresh successful lease renewals
- **WHEN** computation exceeds 20 seconds
- **THEN** computation duration alone does not fail readiness or liveness

#### Scenario: Shutdown stops readiness before draining

- **GIVEN** a responsive worker receives a shutdown signal
- **WHEN** shutdown begins
- **THEN** readiness fails immediately and no further jobs are claimed
- **AND** existing trace termination, candidate draining, lease fencing and retries are preserved
- **AND** the worker's probe is unavailable after exit

#### Scenario: Shutdown cancels an uncommitted queue claim

- **GIVEN** a worker is waiting for a queue claim to complete and the claim has not committed
- **WHEN** the worker begins shutdown
- **THEN** the claim is cancelled and its transaction is rolled back, leaving the job unclaimed
- **AND** a claim that committed before cancellation takes effect follows the existing claimed-job handling

#### Scenario: Worker failure does not change API liveness

- **GIVEN** the worker is unavailable or has lost database evidence
- **WHEN** the API process receives its liveness request
- **THEN** the API's own liveness behavior is unchanged
