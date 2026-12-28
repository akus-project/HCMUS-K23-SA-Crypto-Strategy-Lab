# Spec Delta

## Purpose

Defines the observable release gate that prevents exposing multi-user research until identity, isolation, recovery and independent denial evidence exist.

## ADDED Requirements

### Requirement: Fail-closed multi-user enablement

Multi-user ingress SHALL remain unavailable until identity verification, complete owner quarantine, bounded admission, private delivery, workload separation, negative tests and a separately approved deployment gate have been verified on a single recorded revision. Missing or failing evidence SHALL NOT be reported as passing CI or a completed independent review; the trusted loopback demo SHALL remain separate.

#### Scenario: Missing independent review
- **GIVEN** all routine CI jobs pass but an independent two-owner negative-path review has not been recorded
- **WHEN** public multi-user enablement is requested
- **THEN** enablement remains denied and the missing review is reported

#### Scenario: Failed migration or transport trial
- **GIVEN** legacy attribution, rollback or network denial evidence is incomplete or fails
- **WHEN** release readiness is assessed
- **THEN** public traffic remains disabled without hiding the failure behind successful unrelated checks

#### Scenario: Complete evidence
- **GIVEN** the required exact-revision negative matrix, local checks, seven named CI jobs and separate deployment approval have passed
- **WHEN** readiness is assessed
- **THEN** the evidence identifies that revision and its approvals; it does not close an independent course-defense rehearsal or itself deploy the system
