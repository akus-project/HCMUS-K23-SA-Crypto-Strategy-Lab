# Spec Delta

## Purpose

Collect crypto news, normalize and store it, classify sentiment, and expose timestamped
sentiment to strategies without coupling news providers or models to the strategy engine.

## ADDED Requirements

### Requirement: News collection

The system SHALL collect news from a configured provider and normalize each item with an
identifier, title, content, source, published time, crawl time, related coins, and URL.

#### Scenario: Normalized item

- **WHEN** a provider returns a news item
- **THEN** the system stores it with all required fields populated

#### Scenario: Duplicate news

- **WHEN** the same news item is delivered more than once
- **THEN** the system stores one item and does not create a duplicate

### Requirement: Provider abstraction

Adding a news provider SHALL NOT require changes to news storage, sentiment classification,
or strategy behavior.

#### Scenario: Second provider

- **WHEN** a second news provider is registered
- **THEN** its items are normalized into the same stored format and processed by the same sentiment pipeline

### Requirement: Sentiment classification

The system SHALL classify each stored news item as POSITIVE, NEUTRAL, or NEGATIVE and
assign a sentiment score between -1 and 1.

The classification result SHALL distinguish confidence in the assigned label, between
0 and 1, from the signed sentiment score. A NEUTRAL result SHALL have a zero signed
score. Each result SHALL identify its model version and score-mapping version.

#### Scenario: Confidence and direction are distinct

- **GIVEN** a fixed classifier result mapped to NEGATIVE with confidence 0.8 and signed score -0.7
- **WHEN** the system exposes the classification result
- **THEN** it returns NEGATIVE, confidence 0.8, score -0.7, and the model and score-mapping versions without treating confidence as positive sentiment

#### Scenario: Neutral score

- **GIVEN** a fixed classifier result mapped to NEUTRAL
- **WHEN** the system exposes the classification result
- **THEN** it returns a zero signed score and a separate confidence between 0 and 1

#### Scenario: Positive item

- **WHEN** a news item expresses positive market news
- **THEN** the system classifies it as POSITIVE with a score above zero

#### Scenario: Negative item

- **WHEN** a news item expresses negative market news
- **THEN** the system classifies it as NEGATIVE with a score below zero

#### Scenario: Neutral item

- **WHEN** a news item is neutral or has insufficient signal
- **THEN** the system classifies it as NEUTRAL with a score at or near zero

### Requirement: Sentiment snapshot

The system SHALL expose an aggregated sentiment snapshot per coin over a configurable time
window, including the window, score, label, and generation time.

#### Scenario: Window aggregation

- **WHEN** a coin has classified news items within the configured window
- **THEN** the snapshot aggregates those items and reports the score, label, and timestamp

#### Scenario: No recent news

- **WHEN** a coin has no news in the configured window
- **THEN** the snapshot reports NEUTRAL with a zero score and the generation time

### Requirement: Sentiment distribution

The system SHALL expose the count and percentage of POSITIVE, NEUTRAL, and NEGATIVE news
items for a coin and time window.

#### Scenario: Distribution

- **WHEN** a coin has ten classified items in the window
- **THEN** the distribution reports the count and percentage for each label and the percentages sum to 100

#### Scenario: No news distribution

- **WHEN** a coin has no news in the window
- **THEN** the distribution reports zero counts and zero percentages

### Requirement: Sentiment strategy

The system SHALL provide a strategy that returns BUY when the sentiment score is above a
positive threshold, SELL when below a negative threshold, and HOLD otherwise.

#### Scenario: Positive sentiment

- **WHEN** the sentiment score is above the positive threshold
- **THEN** the strategy returns BUY

#### Scenario: Negative sentiment

- **WHEN** the sentiment score is below the negative threshold
- **THEN** the strategy returns SELL

#### Scenario: Neutral sentiment

- **WHEN** the sentiment score is between the thresholds
- **THEN** the strategy returns HOLD

### Requirement: Failure isolation

A news provider or sentiment classification failure SHALL NOT block market data, charts,
or backtests.

#### Scenario: Provider unavailable

- **WHEN** the news provider is unavailable
- **THEN** market data, charts, and backtests continue, and the news failure is reported separately

#### Scenario: Model unavailable

- **WHEN** sentiment classification fails for an item
- **THEN** the item remains stored without a sentiment result and the rest of the pipeline continues

### Requirement: Published-time ordering

Sentiment snapshots SHALL use each news item's published time, not its crawl time, and
SHALL NOT include items published outside the configured window.

#### Scenario: Late crawl of old news

- **WHEN** an item published outside the window is crawled late
- **THEN** it does not enter the current sentiment snapshot

### Requirement: Point-in-time provenance

Historical as-of sentiment snapshots SHALL include only items whose published time and
crawl time are at or before the decision time `T` and within `(T - W, T]`, and SHALL record
an immutable provenance identity for the inputs used.

#### Scenario: Future or post-decision crawl excluded

- **GIVEN** a decision time `T` and lookback window `W`
- **WHEN** an item has `published_at > T` or `crawled_at > T`
- **THEN** it is excluded from the as-of snapshot at `T`

#### Scenario: Immutable snapshot provenance

- **GIVEN** a set of eligible classified items, a model version, and a score-mapping version for `(coin, T, W)`
- **WHEN** a sentiment snapshot is generated
- **THEN** the snapshot records the model version, score-mapping version, and a deterministic `input_hash` that repeats identically for identical inputs and changes when the inputs change
