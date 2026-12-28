# Tasks

## 1. Atomic identities

- [x] 1.1 Add failing commit/rollback and duplicate-lease fixtures, persist unique accepted result/context revision/outbox identity in one fenced transaction and verify zero phantom events. Required checks — `Analyze Code / integration`.
- [x] 1.2 Define bounded pointer-only versioned event contents and source revision readback; verify invalid/speculative candidates emit none and old experiments remain readable. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. PostgreSQL shadow parity

- [x] 2.1 Build a bounded PostgreSQL shadow projector using stored metrics; verify null eligibility, ties and new/old contexts against synchronous ranking without dual visible writers. Required checks — `Analyze Code / integration`.
- [x] 2.2 Expose staged source/projected revisions and stale flag, test failure/rebuild and recorded comparison evidence, then remove abandoned shadow probes and dead code. Required checks — `Analyze Code / integration`, `Analyze Code / docs`.
