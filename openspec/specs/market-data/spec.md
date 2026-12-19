# market-data Specification

## Purpose
Provide normalized historical and live market data for supported crypto pairs and
timeframes, including recovery from stream interruptions.

## Requirements

### Requirement: Historical candles

The system SHALL return historical candles for a supported symbol and timeframe over a
requested time range, including candles whose open time equals either boundary, ordered
by open time ascending and containing open, high, low, and close for every candle. Volume
MAY be null when the source has no volume value. If any candle in the requested range is
missing, the system SHALL reject the request and return no partial data.

#### Scenario: Complete range

- **WHEN** a client requests BTCUSDT 5m candles for a closed time range
- **THEN** the system returns one candle per interval in ascending order with the requested fields populated

#### Scenario: Inclusive range boundaries

- **WHEN** candles exist with open times equal to both the requested start and end
- **THEN** the response includes both boundary candles

#### Scenario: Unsupported request

- **WHEN** a client requests an unsupported symbol, timeframe, or an invalid range
- **THEN** the system rejects the request with an error that identifies the invalid input and returns no partial data

#### Scenario: Missing volume

- **WHEN** a source candle has no volume value
- **THEN** the returned candle preserves volume as null without inventing a value

#### Scenario: Missing candle in requested range

- **WHEN** one expected candle is absent within an otherwise valid range
- **THEN** the system rejects the request and returns no partial data

### Requirement: Live candle updates

The system SHALL publish updates for subscribed symbols and timeframes as new candles
arrive, and SHALL publish a closed candle within 5 seconds of the source's close event
under normal operation.

#### Scenario: Closed candle published

- **WHEN** a subscribed 5m candle closes at the source
- **THEN** the system publishes the closed candle with its final OHLCV values within 5 seconds

#### Scenario: In-progress update

- **WHEN** the source reports a price change within an open candle
- **THEN** subscribers receive an updated in-progress candle for that interval

### Requirement: Candle aggregation

The system SHALL aggregate 1m candles into 5m, 15m, 1h, and 4h candles such that each
aggregate opens at the first base candle's open, closes at the last base candle's close,
uses the maximum high and minimum low, and sums volume only when every source volume is
present.

#### Scenario: Five one-minute candles aggregate

- **WHEN** five consecutive 1m candles are available for a 5m interval
- **THEN** the 5m candle has the first open, maximum high, minimum low, last close, and summed volume

#### Scenario: Missing source volume

- **WHEN** any 1m candle in an aggregate interval has null volume
- **THEN** the aggregate volume is null

#### Scenario: Incomplete interval

- **WHEN** an aggregate interval does not yet have all base candles
- **THEN** the system marks the aggregate as open and does not treat it as final

### Requirement: Reconnect and gap recovery

The system SHALL reconnect after a market stream disconnect and backfill any candles
missing from the reconnect window, and SHALL NOT store or publish duplicate candles for
the same symbol, timeframe, and open time.

#### Scenario: Stream interruption

- **WHEN** a market stream disconnects for three minutes and then reconnects
- **THEN** the system fills the missing candles and resumes live updates without duplicate open times

#### Scenario: Duplicate delivery

- **WHEN** the source delivers the same candle twice
- **THEN** the system stores one candle and publishes at most one final update for that open time

### Requirement: Failure isolation

A failure affecting one symbol or timeframe SHALL NOT stop data updates for other
subscribed symbols or timeframes.

#### Scenario: One stream fails

- **WHEN** the ETHUSDT stream fails while BTCUSDT is healthy
- **THEN** BTCUSDT updates continue and the ETHUSDT failure is reported separately

### Requirement: Supported market scope

The system SHALL support BTCUSDT and ETHUSDT across 1m, 5m, 15m, 1h, and 4h timeframes,
and SHALL reject symbols or timeframes outside the configured scope.

#### Scenario: Supported pair

- **WHEN** a client subscribes to BTCUSDT 15m
- **THEN** the subscription is accepted and receives live updates

#### Scenario: Out-of-scope pair

- **WHEN** a client subscribes to a symbol not in the configured scope
- **THEN** the system rejects the subscription with a clear error

#### Scenario: Unsubscribe from one context

- **GIVEN** a connection subscribes to two supported candle contexts
- **WHEN** the client unsubscribes from one context and receives acknowledgment
- **THEN** subsequent updates arrive only for the context still subscribed

#### Scenario: Slow subscriber

- **WHEN** a subscriber falls behind and its buffer cannot accept a final candle
- **THEN** the server closes that connection so the client can refetch history and reconnect
