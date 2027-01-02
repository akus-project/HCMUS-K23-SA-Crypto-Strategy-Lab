# Spec Delta

## ADDED Requirements

### Requirement: Historical sentiment strategy availability

For a historical decision at T, the sentiment strategy SHALL use only items published within `(T-W, T]`, first crawled no later than T and classified by T for its pinned model/mapping. Missing or unclassified input SHALL produce HOLD with an unavailable-input state, not an invented NEUTRAL classification. A display snapshot for a no-news window SHALL retain its existing neutral display behavior and SHALL NOT establish a historical classification.

#### Scenario: Late arrival and later classification

- **GIVEN** one article published inside the window but first crawled after T and another first crawled by T but classified after T
- **WHEN** the strategy evaluates the snapshot at T
- **THEN** neither future-available classification affects its historical signal, and missing input produces HOLD with an unavailable state

#### Scenario: Valid historical threshold

- **GIVEN** an eligible, classified snapshot available by T with a pinned positive score above the configured positive threshold
- **WHEN** the sentiment strategy runs at T
- **THEN** it returns BUY using that snapshot and does not read later classifications

### Requirement: Optional sentiment-dependent admission

Technical-only backtests and searches SHALL continue when sentiment input is unavailable. Sentiment-dependent search SHALL be admitted only when its required dataset, versioned classifications and bounded capacity are available; rejection SHALL not create a partial experiment.

#### Scenario: Model unavailable

- **GIVEN** an unavailable model and a valid technical-only search
- **WHEN** a sentiment-dependent search and the technical search are requested
- **THEN** the former is rejected with an explicit missing-input reason while the latter can continue
