# Spec Delta

## ADDED Requirements

### Requirement: New-run replay lineage

Every newly accepted versioned-search experiment SHALL retain the full child definition identities/versions, selected final-candle range and content hash, combination policy, algorithm identity/version/seed/cursor, execution costs/capital, engine version and packaged source digest. Earlier experiments SHALL remain readable without fabricated provenance fields.

#### Scenario: Reproduce accepted result

- **GIVEN** a completed versioned-search experiment and unchanged pinned inputs
- **WHEN** its recorded inputs are replayed on the matching engine/build
- **THEN** trades and metrics match the stored result under the existing numeric regime

#### Scenario: Older result

- **GIVEN** an experiment recorded before the additional lineage fields existed
- **WHEN** it is read
- **THEN** its original result remains accessible and absent provenance is not represented as a verified digest
