## ADDED Requirements

### Requirement: Queue telemetry

The API SHALL expose measured PostgreSQL queue state at `/metrics` in Prometheus text format.
The response SHALL report job counts by fixed job class and state, age of the oldest ready job
by job class, recorded attempts by class and state, terminal execution-duration histograms, and
separate counts for candidate outcome failures and infrastructure/job failures. Metric labels
SHALL use only fixed job classes, states, and outcomes; they SHALL NOT contain request, run, job,
or experiment identifiers.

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

### Requirement: Operational log correlation

Operational logs SHALL include the request identifier for API requests, the job identifier for
worker job processing, and both job and experiment identifiers when a candidate experiment is
completed.

#### Scenario: Candidate completion connects the job and experiment

- **GIVEN** a worker completes a candidate evaluation and persists its experiment
- **WHEN** the worker emits the candidate completion event
- **THEN** the structured log contains the corresponding job and experiment identifiers
