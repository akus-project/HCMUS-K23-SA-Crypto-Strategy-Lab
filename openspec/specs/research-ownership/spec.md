# research-ownership Specification

## Purpose

Keeps each researcher's definitions, runs, experiments and derived details private, with older unowned records quarantined from new identities.

## Requirements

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

#### Scenario: Global ranking is not a private view
- **GIVEN** an OIDC researcher has valid access to their own research
- **WHEN** they request the global leaderboard or shadow ranking status before private ranking is available
- **THEN** both requests return the same unavailable response without rows, ranks, counts, revisions or another researcher's error status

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

#### Scenario: Authorized inactive whole-graph attribution
- **GIVEN** a separately authorized operator identifies an inactive, exclusively attributable legacy research graph, a target identity, an actor and a reason
- **WHEN** attribution succeeds
- **THEN** all its research roots and result pointers move together, its descendants retain access through their parents, and immutable audit evidence records unchanged payload counts and hashes
- **AND** an active, shared, ambiguous or already-attributed graph is refused without partial ownership or audit changes

#### Scenario: Read-only recovery preserves legacy lookup
- **GIVEN** owner metadata is retained and recovery disables research writes and OIDC access
- **WHEN** an operator opens the verified loopback-only trusted-demo view
- **THEN** legacy definitions, runs, experiments and trades remain readable with original provenance while an attempted research write is refused
