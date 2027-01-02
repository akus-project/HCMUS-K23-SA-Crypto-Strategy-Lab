# Spec Delta

## ADDED Requirements

### Requirement: Sentiment-dependent replay identity

An accepted experiment using historical sentiment SHALL record decision time/window, immutable selected-input hash, model and mapping versions and the classification availability used at those decisions. A later article, classification or model version SHALL NOT silently change an existing experiment or its replay inputs.

#### Scenario: Late classification does not rebind

- **GIVEN** a completed sentiment-dependent experiment and an article classified after one of its decisions
- **WHEN** the experiment is retrieved or replayed from its recorded inputs
- **THEN** the original trade/metric result and snapshot identity remain unchanged, and any run with newly available input has a distinct identity
