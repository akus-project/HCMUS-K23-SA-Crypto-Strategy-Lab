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

### Requirement: Operational log correlation

Operational logs SHALL include the request identifier for API requests, the job identifier for
worker job processing, and both job and experiment identifiers when a candidate experiment is
completed.

#### Scenario: Candidate completion connects the job and experiment

- **GIVEN** a worker completes a candidate evaluation and persists its experiment
- **WHEN** the worker emits the candidate completion event
- **THEN** the structured log contains the corresponding job and experiment identifiers
