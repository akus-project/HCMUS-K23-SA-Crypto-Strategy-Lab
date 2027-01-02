# private-result-delivery Specification

## Purpose
Keeps derived ranking and live research hints private for each researcher while preserving shared market notifications and committed result authority.
## Requirements
### Requirement: Private projection and lineage

Visible and shadow ranking, counts, pagination, source/projected revisions, stale state and notifications SHALL be scoped to the authenticated owner and full market/range context. Ranking SHALL preserve the existing eligible result set, score, null/tie ordering and committed experiment provenance. Duplicate, delayed or unsupported delivery SHALL NOT expose or reassign research across owners.

#### Scenario: Same context and replay
- **GIVEN** two owners have committed results for the same market context and a result pointer is redelivered
- **WHEN** either requests visible or shadow rank and revision
- **THEN** only that owner's results and watermarks appear, ordering is unchanged and replay adds no duplicate ranking effect

#### Scenario: Projection outage
- **GIVEN** a projector or transport is unavailable
- **WHEN** an owner reads their committed experiment and ranking
- **THEN** the experiment remains readable and any rank staleness is explicitly owner-scoped without borrowing another owner's revision

### Requirement: Authorized WebSocket research subscriptions

Protected WebSocket research subscriptions SHALL require an authenticated, short-lived, single-use handshake ticket; expiration, replay and a foreign research subscription SHALL be denied. Shared candle events SHALL contain no private research data, token or ticket. Research hints SHALL target only the owner and trigger an authorized REST refetch rather than serving as result authority.

#### Scenario: Replay or foreign subscription
- **GIVEN** an expired, reused or foreign-owner ticket/subscription
- **WHEN** the client connects, subscribes or reconnects
- **THEN** the protected channel is denied and no private hint or rank metadata is delivered

#### Scenario: Shared market feed
- **GIVEN** authenticated owners follow the same candle context
- **WHEN** a candle and one owner's rank change occur
- **THEN** both may receive the shared candle, but only the result owner receives the research hint and must refetch through authorized REST

