# Tasks

## 1. Durable transport and consumption

- [ ] 1.1 Add failing before/after-XADD crash fixtures, implement bounded outbox lease/publish/mark and verify repeated delivery never duplicates accepted results. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
- [ ] 1.2 Add pending-reclaim and out-of-order fixtures for two projector replicas; serialize per context, recompute rank from committed metrics and acknowledge only after rank transaction. Required checks — `Analyze Code / integration`.
- [ ] 1.3 Add bounded poison quarantine/redrive and source/projected reconciliation after Redis loss, trim or database outage; verify other contexts continue and backlog/health stays explicit. Required checks — `Analyze Code / integration`, `Analyze Code / lint` (runs `make security`).

## 2. Cutover and measured fallback

- [ ] 2.1 Switch a parity-checked canary context to a single projector writer and revision/stale read; verify committed experiment lookup and old-client compatibility without unapproved UI work. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.2 Compare PG-only and Redis trial lag, recovery and resource cost on fixed inputs; record rollback drill and exact local setup, remove temporary probes/dead code without deleting outbox history. Required checks — `Analyze Code / integration`, `Analyze Code / docs`, `Analyze Code / build`.
