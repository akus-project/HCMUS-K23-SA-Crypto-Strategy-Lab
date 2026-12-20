# vm-dev-deployment Specification

## Purpose

Deploy the complete application stack with Helm onto a single-node k3s cluster on the temporary dev VM from a GitHub self-hosted runner, as a temporary alternative to the Azure AKS deployment while preserving verified-revision dev-push deployment semantics.

## Requirements

### Requirement: Deploy only successful dev analysis on the VM runner

Deployment SHALL follow only a successful same-repository dev push analysis, including successful image publication. Pull requests, failed analyses, canceled analyses, and foreign repositories SHALL NOT deploy. The deployment job SHALL run on the VM's self-hosted runner identified by the `instabox-dev` label.

#### Scenario: Verified revision deploys

- **GIVEN** a successful Analyze Code dev push run and a reachable VM k3s cluster
- **WHEN** deployment runs
- **THEN** the VM namespace runs backend and web images tagged with that run's full commit, even if dev has since advanced

#### Scenario: Ineligible run is skipped

- **GIVEN** a pull request, foreign repository, failed, or canceled Analyze Code run
- **WHEN** its completion event arrives
- **THEN** no deployment job runs

### Requirement: VM namespace and credentials

Deployment SHALL create namespace `crypto-strategy-lab-dev` on the VM cluster and create its Secrets and ConfigMap at deployment time from `VM_DEV_DB_*` repository secrets and the workflow token. Credential values SHALL NOT appear in Helm values, rendered manifests, source control, or job logs. The job SHALL fail before making changes when a required secret is missing.

#### Scenario: Database secret missing

- **GIVEN** a `VM_DEV_DB_*` repository secret is not configured
- **WHEN** deployment runs
- **THEN** the job fails before creating or changing cluster resources

### Requirement: Ordered stack startup and verification

Deployment SHALL start PostgreSQL and wait for readiness, apply role initialization and migrations, and only then start the api, worker, and web tiers. The job SHALL run the charts' runtime smoke tests and SHALL report the web URL only after rollouts and smoke tests pass. A failure SHALL fail the deployment without deleting stored database data.

#### Scenario: Startup succeeds in order

- **GIVEN** a reachable VM cluster with published images and configured secrets
- **WHEN** deployment runs
- **THEN** PostgreSQL becomes ready before roles are initialized, migrations complete before api and worker start, smoke tests pass, and the job reports the web URL

#### Scenario: Migration fails

- **GIVEN** a deployment whose database migration fails
- **WHEN** startup is attempted
- **THEN** the deployment job fails, api and worker are not started, and the database volume is retained
