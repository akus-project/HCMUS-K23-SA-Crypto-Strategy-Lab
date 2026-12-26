# Spec Delta

## ADDED Requirements

### Requirement: Shadow projection comparison

During shadow evaluation, an independently rebuilt context ranking SHALL be comparable with the currently visible ranking without changing the visible ranking's ownership. The shadow read SHALL report committed source revision, shadow projected revision and whether the latter is behind. A committed experiment SHALL remain readable even when shadow projection fails.

#### Scenario: Shadow falls behind

- **GIVEN** the visible synchronous leaderboard and a shadow projection of the same context
- **WHEN** a new eligible experiment commits while shadow processing is unavailable
- **THEN** the experiment remains readable, the visible ranking remains owned by its current writer, and the shadow read reports projected revision below source revision with stale true

#### Scenario: Rebuild parity

- **GIVEN** stored eligible and ineligible experiments with score ties
- **WHEN** the shadow ranking catches up to the source revision
- **THEN** its eligible rows and ordering match the current ranking, and the shadow read reports stale false
