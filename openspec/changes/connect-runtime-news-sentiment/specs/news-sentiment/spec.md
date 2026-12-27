# Spec Delta

## ADDED Requirements

### Requirement: Bounded runtime classification pass

An operator SHALL be able to run one bounded collection and model classification pass independently of dashboard reads. The result SHALL distinguish collected, stored, classified and unclassified outcomes. No placeholder result may be presented as a model prediction.

#### Scenario: Read back a genuine classification

- **GIVEN** an eligible provider article and the pinned model available locally
- **WHEN** the operator completes a pass and repeats collection with the same article
- **THEN** one canonical article remains with its original first-seen time, classification, confidence, signed score and model and mapping versions visible in stored reads for the matching window

#### Scenario: Missing model and subsequent recovery

- **GIVEN** a stored article with no classification and unavailable model assets
- **WHEN** the operator runs classification and later retries with valid assets
- **THEN** the first pass reports the failure and leaves the article unclassified, then the retry classifies it without duplicating it

#### Scenario: Provider deadline or empty feed

- **GIVEN** existing stored results and an active technical backtest
- **WHEN** collection times out or the provider returns an empty feed
- **THEN** the pass distinguishes failure from zero collected items, preserves existing results and allows chart updates and the backtest to continue
