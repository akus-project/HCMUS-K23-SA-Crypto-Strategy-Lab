# leaderboard Specification

## Purpose
Rank strategy results within a comparable market context and expose a Top-K view that
updates as new experiments complete.
## Requirements
### Requirement: Context-scoped ranking

The system SHALL group leaderboard entries by symbol, timeframe, and dataset range.
Results from different contexts SHALL NOT be ranked against each other in the same
leaderboard.

#### Scenario: Separate contexts

- **WHEN** experiments exist for BTCUSDT 5m and ETHUSDT 4h
- **THEN** each context has its own leaderboard and entries are not mixed

#### Scenario: New context

- **WHEN** the first experiment for a context completes
- **THEN** the system creates a leaderboard for that context with that entry

### Requirement: Documented ranking

The system SHALL rank entries by a documented score. Ties SHALL be broken by higher total
return, then lower maximum drawdown, then earlier completion time.

#### Scenario: Higher score ranks first

- **WHEN** two entries have different scores in the same context
- **THEN** the higher score receives the better rank

#### Scenario: Tie break

- **WHEN** two entries have the same score in the same context
- **THEN** the entry with higher total return ranks first, then the one with lower maximum drawdown, then the earlier completion

### Requirement: Top-K view

The system SHALL expose the top K entries for a context, with a default K of 10 and a
configurable value.

#### Scenario: Default Top-K

- **WHEN** a context has more than ten ranked entries
- **THEN** the default view returns the first ten in rank order

#### Scenario: Configurable K

- **WHEN** a client requests a different K
- **THEN** the system returns at most K entries in rank order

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

### Requirement: Entry traceability

Every leaderboard entry SHALL reference the experiment, strategy version, parameters, and
dataset that produced it.

#### Scenario: Inspect an entry

- **WHEN** a user selects a leaderboard entry
- **THEN** the system shows the experiment, strategy version, parameters, and dataset for that entry

### Requirement: Entry metrics

Every leaderboard entry SHALL expose its score, total return, net profit or loss, win
rate, maximum drawdown, trade count, profit factor, and Sharpe ratio. Results with a
null profit factor or Sharpe ratio, including otherwise valid no-trade results, SHALL
be excluded from ranking.

#### Scenario: Complete row

- **WHEN** a leaderboard entry is returned
- **THEN** the response includes the score and every required metric for that experiment

#### Scenario: Missing metric

- **WHEN** an entry lacks a required metric
- **THEN** the entry is excluded from the leaderboard

#### Scenario: Defined null metrics

- **WHEN** a completed experiment has a null profit factor or Sharpe ratio
- **THEN** it does not appear in the leaderboard, including when its zero-trade metrics are valid backtest outputs

### Requirement: Sortable metrics

The system SHALL allow clients to sort a context's eligible leaderboard entries by
total return, win rate, maximum drawdown, or Sharpe ratio without re-running backtests.
Because entries with null required metrics are excluded, they never participate in
ascending or descending sorting.

#### Scenario: Sort by return

- **WHEN** a client requests the leaderboard sorted by total return
- **THEN** entries are ordered by total return descending and keep their stored experiments

#### Scenario: Sort by drawdown

- **WHEN** a client requests the leaderboard sorted by maximum drawdown
- **THEN** entries are ordered by smallest drawdown first

### Requirement: Invalid results excluded

The system SHALL exclude failed, incomplete, or invalid experiments from the leaderboard.

#### Scenario: Failed experiment

- **WHEN** an experiment fails or lacks required metrics
- **THEN** it does not appear in any leaderboard

### Requirement: Re-ranking from stored metrics

The system SHALL allow the score formula to change and re-rank existing entries from
stored metrics without re-running backtests.

#### Scenario: Score change

- **WHEN** the score formula is updated
- **THEN** affected leaderboards recompute ranks from existing metrics, return the updated scores and ranks to clients, and keep the same experiments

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

### Requirement: Revision-checked ranking recovery

A projector-owned context SHALL advance its visible rank and projected revision atomically from committed eligible experiments using the existing score, null exclusions and tie order. Duplicate, older or out-of-order result notifications SHALL NOT reduce the projected revision. Recovery SHALL rebuild missing revisions without re-running experiments.

#### Scenario: Duplicate and gap

- **GIVEN** two committed results for one context whose notifications arrive out of order and one is repeated
- **WHEN** projection and reconciliation complete
- **THEN** each eligible experiment appears once, the existing tie ordering holds, and projected revision equals source revision

