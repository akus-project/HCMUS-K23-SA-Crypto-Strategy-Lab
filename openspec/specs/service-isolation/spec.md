# service-isolation Specification

## Purpose
Confines non-browser workloads and secret-bearing transports so a later multi-user release cannot bypass owner checks through shared service access.

## Requirements

### Requirement: Workload and credential separation

Migration, API, search, projection and optional model workloads SHALL receive only the privileges required for their own resources. A browser credential SHALL NOT act as a workload credential; a workload identity SHALL NOT grant a researcher access to another researcher's records. Credentials and tokens SHALL NOT appear in images, browser bundles, application errors or operational logs.

#### Scenario: Cross-role attempt
- **GIVEN** a projector or model workload attempts a migration operation or an unrelated private read
- **WHEN** it accesses protected storage
- **THEN** the operation is denied without expanding the workload's grants

#### Scenario: Credential rotation
- **GIVEN** an old workload credential is revoked after rotation
- **WHEN** it is reused
- **THEN** it cannot access the former resources, while current narrowly scoped credentials continue their own work

### Requirement: Private authenticated transport

Multi-user ingress SHALL require approved TLS and origins; database, broker and model interfaces SHALL NOT have public listeners. Inter-service transport across deployment trust zones SHALL be authenticated and encrypted. Missing required isolation SHALL prevent multi-user exposure while retaining loopback-only trusted-demo operation.

#### Scenario: Exposed backend or missing TLS
- **GIVEN** a proposed public deployment with plaintext ingress or a publicly reachable database, broker or model port
- **WHEN** deployment readiness is checked
- **THEN** multi-user traffic remains disabled

#### Scenario: Local demo
- **GIVEN** the trusted local demo is bound to loopback with its local-only principal
- **WHEN** the public deployment gate is unavailable
- **THEN** the local demo remains usable without acquiring public service privileges
