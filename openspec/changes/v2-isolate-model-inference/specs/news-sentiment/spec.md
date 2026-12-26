# Spec Delta

## ADDED Requirements

### Requirement: Bounded independent classification work

Stored articles awaiting classification SHALL remain available while a separately restartable classifier consumes a finite amount of work. A failed or interrupted classification SHALL remain unclassified or retain an earlier immutable versioned result, with retry without a duplicate result for the same article/model/mapping identity. Classification failure SHALL NOT consume all technical search or market-update capacity.

#### Scenario: Model process restart

- **GIVEN** stored pending articles and an interrupted classification
- **WHEN** its work lease expires and another classifier resumes
- **THEN** each completed article/model/mapping identity has one stored result, while unfinished articles remain explicitly unclassified

#### Scenario: Independent technical work

- **GIVEN** technical search and live charts operating while classification has pending articles
- **WHEN** the feed times out or the model process stops
- **THEN** technical results and market updates continue and model backlog/failure are reported separately, without substituting a neutral score
