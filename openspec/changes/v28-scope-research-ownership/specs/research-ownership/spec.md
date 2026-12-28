# Spec Delta

## Purpose

Keeps each researcher's definitions, runs, experiments and derived details private, with older unowned records quarantined from new identities.

## ADDED Requirements

### Requirement: Owner-bound research access

Research definitions, runs, jobs, experiments, trades, traces and associated histories SHALL retain the owner resolved at acceptance. A researcher SHALL see or mutate only their own research; shared market candles and provider news remain read-only shared inputs. Unknown and foreign resource identifiers SHALL have indistinguishable research responses and SHALL NOT reveal private counts, references or metadata.

#### Scenario: Same market, different owners
- **GIVEN** two researchers have experiments in the same market and range
- **WHEN** either lists, filters, pages, counts or opens a run, definition, experiment, trade or trace
- **THEN** only that researcher's research is returned and foreign identifiers disclose no owner metadata

#### Scenario: Foreign strategy reference
- **GIVEN** a researcher references another researcher's private definition in a backtest or search
- **WHEN** the submission is validated
- **THEN** no work is accepted and no private definition metadata is returned

#### Scenario: Retry or changed email
- **GIVEN** an accepted run is retried or its researcher's email changes
- **WHEN** its worker completes and a result is read
- **THEN** all result lineage retains the original owner and immutable strategy/dataset/version inputs

### Requirement: Quarantined legacy lineage

Existing unowned research SHALL remain under a dedicated legacy identity and SHALL NOT be assigned to the first login or inferred from names, addresses or seeds. Explicit attribution SHALL require separately authorized, auditable action over the complete research graph; trusted-demo access and immutable provenance SHALL survive migration and rollback.

#### Scenario: First login and attribution
- **GIVEN** an unowned historical run with children and ranked results
- **WHEN** a new researcher signs in or tries to claim it without authorized attribution
- **THEN** neither the run nor its children appear in the researcher's views and no attribution occurs

#### Scenario: Partial backfill or rollback
- **GIVEN** a backfill cannot consistently attribute the complete graph
- **WHEN** public research access or rollback is attempted
- **THEN** public access remains disabled; the original result/trade/hash data and isolated trusted-demo read remain available without invented historical events
