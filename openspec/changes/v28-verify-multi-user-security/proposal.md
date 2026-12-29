# Proposal

## Why

Green ordinary CI and a security diagram do not prove tenant separation, recovery or readiness to expose multi-user research. A final release gate needs independently checked negative evidence across the preceding V2.8 changes.

## What Changes

- Require a two-principal/service-role denial matrix, malformed credential and ticket tests, migration/rollback, noisy-tenant and outage trials at an exact revision.
- Keep public access disabled when a security prerequisite or independent negative-path review is missing; report failures instead of marking a planning checklist complete.
- Hand deployment evidence to #48 without taking its live Azure gate and retain #64's unchecked second-operator full-defense rehearsal.
- No second defense rehearsal ticket, production exposure, runtime changes in this PR, CI workflow edit, cleanup or unrelated upgrade.

## Capabilities

### New Capabilities

- `multi-user-security-gate`: observable denial of public enablement until security evidence is complete.

### Modified Capabilities

None.

## Impact

Future negative/fault fixtures, evidence report and deployment gate; depends on the other five V2.8 changes and coordinates #48/#80/#81/#82 without changing their checklists. `Analyze Code / spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs` plus independent security review and #48 deployment gate are later prerequisites.
