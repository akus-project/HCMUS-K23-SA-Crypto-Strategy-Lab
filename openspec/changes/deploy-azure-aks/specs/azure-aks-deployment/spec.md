# Spec Delta

## Purpose

Deploy the complete application stack with Helm onto Azure Kubernetes Service from GitHub Actions, replacing the Killercoda sandbox deployment while preserving verified-revision deployment semantics: automatic for the dev environment and manual for staging and prod.

## ADDED Requirements

### Requirement: Deploy only successful analysis of an eligible revision

Automatic deployment SHALL follow only a successful same-repository dev push analysis, including successful image publication. Staging and prod SHALL deploy only through an explicit manual workflow dispatch. Pull requests, failed analyses, canceled analyses, and foreign repositories SHALL NOT deploy automatically.

#### Scenario: Verified revision deploys

- **GIVEN** a successful Analyze Code dev push run and reachable AKS cluster
- **WHEN** deployment runs
- **THEN** the dev namespace runs backend and web images tagged with that run's full commit, even if dev has since advanced

#### Scenario: Ineligible run is skipped

- **GIVEN** a pull request, foreign repository, failed, or canceled Analyze Code run
- **WHEN** its completion event arrives
- **THEN** no deployment job runs

#### Scenario: Manual environment deploy

- **GIVEN** a manual workflow dispatch selecting environment `staging` or `prod` and a revision
- **WHEN** the dispatch runs
- **THEN** deployment targets that environment's namespace with images tagged by the selected revision's full commit

### Requirement: Per-environment namespaces

Each GitHub Environment SHALL deploy into its own Kubernetes namespace: `crypto-strategy-lab-dev`, `crypto-strategy-lab-staging`, or `crypto-strategy-lab-prod`.

#### Scenario: Dev automatic deployment

- **GIVEN** a successful Analyze Code dev push run
- **WHEN** automatic deployment runs
- **THEN** all resources are created in namespace `crypto-strategy-lab-dev`

### Requirement: Ordered stack startup

Deployment SHALL start PostgreSQL and wait for database readiness, apply role initialization and migrations, and only then start the api and worker and the web tier. A migration, bootstrap, or startup failure SHALL fail the deployment without deleting stored database data.

#### Scenario: Startup succeeds in order

- **GIVEN** a reachable AKS cluster with published images and configured credentials
- **WHEN** deployment runs
- **THEN** PostgreSQL becomes ready before roles are initialized, migrations complete before api and worker start, and runtime smoke tests pass

#### Scenario: Migration fails

- **GIVEN** a deployment whose database migration fails
- **WHEN** startup is attempted
- **THEN** the deployment job fails, api and worker are not started, and the database volume is retained

### Requirement: Credentials stay outside manifests

Database, registry, and Azure credentials SHALL be supplied through GitHub Environment or repository secrets and Kubernetes Secrets created at deployment time. Credential values SHALL NOT appear in Helm values, rendered manifests, source control, or job logs.

#### Scenario: Azure credentials missing

- **GIVEN** Azure credentials are not configured as environment or repository secrets
- **WHEN** deployment runs
- **THEN** the job fails before making changes to the cluster

### Requirement: Public web access

The web tier SHALL be reachable through an Azure LoadBalancer. The api and PostgreSQL SHALL remain internal to the cluster network.

#### Scenario: Deployment succeeds

- **GIVEN** a successful deployment
- **WHEN** the job reports its result
- **THEN** it includes the public URL of the web tier

### Requirement: Runtime verification and persistence

Deployment SHALL run the installed charts' runtime smoke tests and SHALL report success only after those tests pass. Redeployment SHALL reuse the existing database storage and reapply role initialization from current credentials.

#### Scenario: Smoke tests pass

- **GIVEN** an installed release
- **WHEN** its runtime test runs
- **THEN** it succeeds only after requests through the component's own Service succeed

#### Scenario: Redeploy existing cluster

- **GIVEN** an AKS namespace with existing database storage
- **WHEN** a new deployment runs with updated credentials
- **THEN** the existing database data is retained and role passwords match the current secrets
