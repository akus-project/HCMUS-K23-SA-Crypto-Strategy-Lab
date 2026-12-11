# ADR-002: PostgreSQL as store and durable queue

Why PostgreSQL holds both product state and durable background jobs; this is a design decision, not implemented behavior.

The job lifecycle illustrates the recovery states that make a durable queue useful.

![Proposed state machines 2 job diagram](../../artifacts/archify/process/state-machines-2-job.png)

[Editable Archify source](../../artifacts/archify/process/state-machines-2-job.json) | [Interactive view](../../artifacts/archify/process/state-machines-2-job.html)

**Status:** implemented for durable strategy search in OpenSpec task 3.9.

**Decision:** Persist product state, search jobs and progress in PostgreSQL. Claim jobs with `SKIP LOCKED`, leases and retries; emit transient `NOTIFY` hints after committed visible changes.

**Why and when:** The MVP needs pause/resume and crash recovery without a second stateful service. Redis, RabbitMQ and Kafka add operations outside the chosen scope. In-memory work alone cannot recover after restart.

**Consequences:** Database contention and a shared failure point. Idempotent completion, lease reclamation, orchestrator scheduling and read-model ordering need integration evidence. Source: [design](../../../openspec/changes/bootstrap-crypto-strategy-lab/design.md), [search spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md).
