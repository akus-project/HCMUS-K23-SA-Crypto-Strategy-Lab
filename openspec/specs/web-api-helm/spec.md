# web-api-helm Specification

## Purpose

Install the existing web and API applications independently into Kubernetes with explicit runtime inputs and verifiable service routing.

## Requirements

### Requirement: Install independent web and API releases

Separate charts SHALL install one web instance or one API instance with internal service access, independent image tags and release-isolated routing. API upgrades SHALL NOT overlap old and new instances. Web SHALL forward API and WebSocket requests to its explicitly configured API origin.

#### Scenario: Render a configured installation

- **GIVEN** a release name, namespace, image tag, and that component's required runtime configuration
- **WHEN** its chart is rendered
- **THEN** only that component's workload, Service, and runtime test are rendered in the selected namespace

#### Scenario: Versions and API location are independent

- **GIVEN** separately selected API and web image tags and an API origin in another namespace
- **WHEN** the charts are rendered
- **THEN** each workload uses its own tag and web forwards to the configured API origin independently of either release name

### Requirement: Validate runtime inputs and health

Each chart SHALL reject missing image tags and invalid input types. API SHALL also require a database Secret name; web SHALL require an API origin. API SHALL reference existing credentials without rendering their values. API readiness SHALL require database readiness while liveness SHALL report process health. Containers SHALL run without root privileges or service-account tokens.

#### Scenario: Required configuration is absent

- **GIVEN** an empty image tag, missing component runtime configuration, or an invalid input type
- **WHEN** that chart is rendered
- **THEN** rendering fails with a configuration error

#### Scenario: API database is unavailable

- **GIVEN** an installed API that cannot reach its prepared database
- **WHEN** Kubernetes checks readiness
- **THEN** the API is not ready and its readiness failure is distinct from process liveness

### Requirement: Verify installed services

Each chart SHALL provide its own runtime test: API tests readiness and web tests HTTP through its own Service. Uninstall SHALL leave the other release and externally managed database data and Secrets untouched.

#### Scenario: Installed services pass the smoke test

- **GIVEN** a running component with its required runtime inputs
- **WHEN** that chart's runtime test runs
- **THEN** it succeeds only after a successful request through that component's internal Service
