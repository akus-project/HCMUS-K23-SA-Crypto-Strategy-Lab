## Purpose

Run the verified application revision inside an active Killercoda sandbox using a self-hosted Actions runner.

## ADDED Requirements

### Requirement: Deploy only successful main analysis

The analysis workflow SHALL be named Analyze Code and retain its seven existing job names. Deployment SHALL follow only a successful same-repository main push analysis, including successful image publication. Pull requests, failures, and canceled analyses SHALL NOT deploy.

#### Scenario: Verified revision deploys

- **GIVEN** a successful Analyze Code main push run and an available Killercoda runner
- **WHEN** deployment runs
- **THEN** the sandbox runs backend and web images tagged with that run's full commit, even if main has since advanced

#### Scenario: Ineligible run is skipped

- **GIVEN** a pull request, foreign repository, failed, or canceled Analyze Code run
- **WHEN** its completion event arrives
- **THEN** no deployment job runs

### Requirement: Sandbox startup and failure reporting

Deployment SHALL use sandbox-only database credentials, serialize deployments, and retain database volumes across runs. A job SHALL time out within 20 minutes. Missing credentials, authentication, image pull, migration, startup, or readiness errors SHALL fail deployment. Successful deployment SHALL report the dashboard access link. Automatic rollback SHALL NOT run.

#### Scenario: Startup succeeds

- **GIVEN** configured sandbox credentials, published images, and an active sandbox runner
- **WHEN** database initialization, migration, and application startup succeed
- **THEN** API readiness and dashboard HTTP checks pass and the job reports the dashboard access link

#### Scenario: Startup fails

- **GIVEN** an image pull, database migration, service health, or readiness error
- **WHEN** deployment attempts startup
- **THEN** the job fails without deleting the database volume or reporting success
