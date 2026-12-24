# Spec Delta

## ADDED Requirements

### Requirement: Packaged research actions

The packaged dashboard SHALL support catalog and definition reads, definition creation, experiment creation and listing, and search start, status, pause and resume through the dashboard origin. It SHALL preserve request parameters, valid input bodies, upstream validation responses and existing trace and live updates. Unlisted actions MUST remain unavailable.

#### Scenario: Save and query an experiment

- **GIVEN** an empty library and a complete market interval
- **WHEN** a user saves a valid technical definition and runs it
- **THEN** the new version can be retrieved and the experiment appears in the matching range with the same ID and inputs

#### Scenario: Control a running search

- **GIVEN** two eligible versions and a run with work remaining
- **WHEN** the user starts, checks, pauses and resumes the search
- **THEN** start returns 202 and all status and control requests refer to that same run without creating a second one

#### Scenario: Keep error responses distinct

- **GIVEN** the packaged dashboard
- **WHEN** a user submits invalid parameters, invokes an unsupported method or exceeds the upstream response deadline
- **THEN** invalid input retains its validation response, unsupported methods are rejected before forwarding and a timed-out request reports a gateway timeout without reporting success or automatically repeating a write
