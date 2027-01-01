# Tasks

## 1. Service boundary

- [ ] 1.1 Replace shared runtime grants with separately approved migration/API/search/projector/optional ML permissions; verify cross-role denial, legitimate work and restore on disposable PostgreSQL. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
- [ ] 1.2 Apply approved edge/cross-zone TLS, origin and private-port policy without exposing PG/Redis/model; verify public plaintext and cross-role access are denied. Required checks — `Analyze Code / integration`, `Analyze Code / lint` (includes security), `Analyze Code / build`.
- [ ] 1.3 Apply approved scoped secret delivery/rotation and redact authorization, ticket and credential fields; verify revoked credentials fail while local loopback demo remains isolated. Required checks — `Analyze Code / integration`, `Analyze Code / lint` (includes security), `Analyze Code / docs`.

## 2. Closure

- [ ] 2.1 Remove unused shared privileges, temporary files, debug output and dead code; verify role matrix and #48 deployment handoff evidence without claiming live exposure. Required checks — `Analyze Code / lint`, `Analyze Code / docs`, `Analyze Code / build`.
