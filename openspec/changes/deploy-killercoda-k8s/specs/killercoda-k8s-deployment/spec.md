# Spec Delta

## Purpose

Deploy the complete application stack with Helm into a single-node Kubernetes cluster inside the dev Killercoda sandbox, replacing the Compose-based deployment while keeping main-push-only, verified-revision deployment semantics.

## ADDED Requirements

### Requirement: Deploy only successful main analysis

Deployment SHALL follow only a successful same-repository main push analysis, including successful image publication. Pull requests, failed analyses, canceled analyses, and foreign repositories SHALL NOT deploy.

#### Scenario: Verified revision deploys

- **GIVEN** a successful Analyze Code main push run and a reachable dev sandbox cluster
- **WHEN** deployment runs
- **THEN** the cluster runs backend and web images tagged with that run's full commit, even if main has since advanced

#### Scenario: Ineligible run is skipped

- **GIVEN** a pull request, foreign repository, failed, or canceled Analyze Code run
- **WHEN** its completion event arrives
- **THEN** no deployment job runs

### Requirement: Ordered stack startup

Deployment SHALL start PostgreSQL and wait for database readiness, apply role initialization and migrations, and only then start the api and worker and the web tier. API readiness SHALL require database readiness. A migration, bootstrap, or startup failure SHALL fail the deployment without deleting stored database data.

#### Scenario: Startup succeeds in order

- **GIVEN** a reachable cluster with published images and configured credentials
- **WHEN** deployment runs
- **THEN** PostgreSQL becomes ready before roles are initialized, migrations complete before api and worker start, and api readiness and web HTTP checks pass

#### Scenario: Migration fails

- **GIVEN** a deployment whose database migration fails
- **WHEN** startup is attempted
- **THEN** the deployment job fails, api and worker are not started, and the database volume is retained

### Requirement: Credentials stay outside manifests

Database and registry credentials SHALL be supplied as Kubernetes Secrets created at deployment time from repository Actions secrets. Credential values SHALL NOT appear in Helm values, rendered manifests, source control, or job logs.

#### Scenario: Credentials configured

- **GIVEN** repository Actions secrets for database passwords and registry access
- **WHEN** deployment runs
- **THEN** the cluster receives the credentials as Secrets and workloads consume them by reference

#### Scenario: Credentials missing

- **GIVEN** a required repository secret is not configured
- **WHEN** deployment runs
- **THEN** the job fails before startup with an error naming the missing configuration

### Requirement: Dashboard access

The web tier SHALL be reachable through the Killercoda dashboard on the sandbox node port. The api and PostgreSQL SHALL NOT be exposed outside the cluster network.

#### Scenario: Deployment succeeds

- **GIVEN** a successful deployment
- **WHEN** the job reports its result
- **THEN** it includes a dashboard URL that reaches the web tier on the sandbox node port

### Requirement: Runtime verification and persistence

Deployment SHALL run the installed charts' runtime smoke tests and SHALL report success only after those tests pass. Redeployment in the same sandbox SHALL reuse the existing database storage and reapply role initialization from current credentials.

#### Scenario: Smoke tests pass

- **GIVEN** an installed release
- **WHEN** its runtime test runs
- **THEN** it succeeds only after requests through the component's own Service succeed

#### Scenario: Redeploy existing sandbox

- **GIVEN** a sandbox with an existing deployment and database storage
- **WHEN** a new deployment runs with updated credentials
- **THEN** the existing database data is retained and role passwords match the current secrets
