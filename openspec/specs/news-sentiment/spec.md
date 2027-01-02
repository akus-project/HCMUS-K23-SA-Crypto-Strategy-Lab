# news-sentiment Specification

## Purpose
Collect crypto news, normalize and store it, classify sentiment, and expose timestamped
sentiment to strategies without coupling news providers or models to the strategy engine.

## Requirements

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

### Requirement: Stored news reads

The system SHALL expose stored news for BTCUSDT or ETHUSDT without invoking collection or
inference, defaulting to BTCUSDT over a configurable positive time window (defaulting to
one hour). The response SHALL include full-window article and unclassified counts and the
latest eligible crawl time. Classification SHALL be absent explicitly when no result exists
for the active model and mapping.

#### Scenario: Bounded list retains full-window counts

- **GIVEN** three eligible articles, one unclassified, and a requested limit of one
- **WHEN** the stored news list is read
- **THEN** it returns the newest article, a total count of three, and an unclassified count of one

#### Scenario: List limits and deterministic ordering

- **GIVEN** a stored news read with a limit from 1 through 100, defaulting to 50
- **WHEN** eligible articles are returned
- **THEN** at most that limit is returned, ordered by publication time descending and then URL
  and source ascending to break ties

#### Scenario: Publication and crawl cutoffs

- **GIVEN** the recent-hour context ending at time `T`
- **WHEN** an article was published at or before `T - 1 hour`, after `T`, or first crawled after `T`
- **THEN** it is excluded from the list and its full-window counts

#### Scenario: Invalid read context

- **GIVEN** an unsupported coin, a news limit outside 1 through 100, or a nonpositive sentiment window
- **WHEN** the read is requested
- **THEN** it is rejected before storage is queried

#### Scenario: Storage unavailable

- **GIVEN** stored news cannot be read
- **WHEN** news, sentiment, or distribution is requested
- **THEN** it returns a service-unavailable error without substituting empty or neutral results

### Requirement: News workspace

The News workspace SHALL show its BTCUSDT context with an adjustable time range (`1h`, `6h`,
`24h`, `7d`, `30d`, persisted across visits), a paginated card grid (9 items per page) with
provider-colored badges and highlighted external article links, classification filters with
full-window counts, and classified percentages. Unclassified articles SHALL have a separate
count and SHALL NOT receive an invented score or confidence. Capped lists SHALL disclose their
size relative to the full window. Classification direction and confidence SHALL be
distinguished, with model and mapping provenance available on classified cards.

#### Scenario: Filter, pagination, and card grid agree

- **GIVEN** a loaded News workspace containing classified and unclassified articles
- **WHEN** the user selects a sentiment filter or page
- **THEN** the visible cards match the active filter and page without changing the server snapshot

#### Scenario: Persisted time range selection

- **GIVEN** the user selects a non-default time range such as `24h` in the News workspace
- **WHEN** the user leaves and returns to the News workspace
- **THEN** the selected time range remains active and queries that window

#### Scenario: Unclassified article

- **GIVEN** an article without a stored classification
- **WHEN** it is rendered in the card grid
- **THEN** the card reports it as unclassified without displaying a numeric score or confidence

#### Scenario: Load failure and retry

- **GIVEN** a news read fails
- **WHEN** the workspace displays the failure and the user retries after storage recovers
- **THEN** it loads stored results and does not present the failure as a zero-news snapshot

#### Scenario: Pipeline disclosure

- **GIVEN** a loaded news snapshot
- **WHEN** the Pipeline disclosure is opened
- **THEN** it reports stored and classified counts, observed crawl time, and snapshot provenance
  without claiming provider or model health that has not been observed

#### Scenario: Workspace navigation preserves chart contexts

- **GIVEN** independently selected symbols and timeframes in Realtime
- **WHEN** the user opens News through navigation or the workspace command and returns
- **THEN** those chart selections remain unchanged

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
