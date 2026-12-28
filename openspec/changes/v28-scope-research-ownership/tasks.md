# Tasks

## 1. Owner lineage and private reads

- [ ] 1.1 Add failing two-owner/legacy graph tests, apply approved additive owner lineage to definitions, runs, jobs and experiment descendants; verify counts, FK integrity and immutable hashes after backfill. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
- [ ] 1.2 Stamp owner from persisted principal across accepted job, retry and committed result/outbox; verify no client/job-supplied owner can rebind a result. Required checks — `Analyze Code / integration`, `Analyze Code / unit`.
- [ ] 1.3 Scope research REST lists/counts/pages/details/mutations and foreign strategy/trade/trace references at query boundary; verify unknown and foreign IDs expose no private metadata. Required checks — `Analyze Code / integration`, `Analyze Code / unit`.
- [ ] 1.4 Implement separately authorized auditable whole-graph legacy attribution and read-only rollback; verify first login cannot claim and historical result hashes survive. Required checks — `Analyze Code / integration`, `Analyze Code / docs`.

## 2. Closure

- [ ] 2.1 Remove superseded unscoped research access, dead code, temporary files and debug output; verify local migration/rollback evidence and exact-head checks. Required checks — `Analyze Code / lint`, `Analyze Code / build`, `Analyze Code / docs`.
