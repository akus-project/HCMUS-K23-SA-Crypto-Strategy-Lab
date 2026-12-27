# Proposal

## Why

#63 owns real model packaging/inference, but running classification in the same capacity domain as technical research cannot prove failure isolation under overlapping load.

## What Changes

- Consume stored pending classification through bounded leased model jobs in a separately restartable process role.
- Keep classification identity versioned, retry without duplicate predictions, and report unclassified/backlog/health honestly when provider or model fails.
- Compare one and two model processes while technical searches and charts remain available; use #63's approved model only after its packaging gate passes.
- No new HTTP inference service, model replacement, sentiment-based search, UI redesign, unapproved dependency or unrelated refactor.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `news-sentiment`: independently bounded inference and observable failure/retry state.

## Impact

News worker/leased storage, operational role and resource budget; any schema/deployment changes require explicit approval. Evidence: `Analyze Code / unit`, `integration`, `build`. Depends on #63 for real inference; PR #75 remains separate pending work.
