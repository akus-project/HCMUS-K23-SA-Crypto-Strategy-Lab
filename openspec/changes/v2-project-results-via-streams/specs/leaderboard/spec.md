# Spec Delta

## MODIFIED Requirements

### Requirement: Live leaderboard updates

The system SHALL update the leaderboard after a new experiment completes without requiring a page reload. For a projector-owned context, rank reads MAY lag committed experiments but SHALL report source revision, projected revision and stale status until caught up; a lost or duplicate live hint SHALL NOT be treated as a committed ranking update. At most one writer SHALL own a context's visible ranking at a time.

#### Scenario: New top entry

- **WHEN** a completed experiment outranks the current first entry
- **THEN** the leaderboard eventually reflects the new order without a page reload, and reports stale while projection has not reached the experiment's source revision

#### Scenario: Concurrent updates to one context

- **GIVEN** a context has eligible completed experiments
- **WHEN** two ranking updates for that context overlap
- **THEN** both updates succeed and the leaderboard contains each eligible experiment once in rank order after projection catches up

#### Scenario: Lost hint during projector outage

- **GIVEN** an experiment has committed but its context projection is unavailable
- **WHEN** a client refetches the rank after a dropped or repeated update hint
- **THEN** it sees source revision greater than projected revision with stale true; the experiment remains separately readable

## ADDED Requirements

### Requirement: Revision-checked ranking recovery

A projector-owned context SHALL advance its visible rank and projected revision atomically from committed eligible experiments using the existing score, null exclusions and tie order. Duplicate, older or out-of-order result notifications SHALL NOT reduce the projected revision. Recovery SHALL rebuild missing revisions without re-running experiments.

#### Scenario: Duplicate and gap

- **GIVEN** two committed results for one context whose notifications arrive out of order and one is repeated
- **WHEN** projection and reconciliation complete
- **THEN** each eligible experiment appears once, the existing tie ordering holds, and projected revision equals source revision
