# Spec Delta

## ADDED Requirements

### Requirement: Pinned indexed candidate source

Each new versioned search run SHALL record its algorithm identity/version, seed, eligible strategy versions and cursor format; candidate index SHALL identify one deterministic candidate or exhaustion. Resume SHALL reject missing or changed pinned inputs, rather than silently selecting a default generator.

#### Scenario: Alternate algorithm shares evaluation

- **GIVEN** two supported algorithm versions that produce the same candidate at an index
- **WHEN** each candidate completes against the same frozen dataset
- **THEN** both produce identical trades and metrics through the existing evaluation path

#### Scenario: Incompatible resume

- **GIVEN** a run with a persisted algorithm version and cursor
- **WHEN** that version, cursor format or eligible definition set is unavailable on resume
- **THEN** the run reports the incompatible identity and writes no new candidate experiment
