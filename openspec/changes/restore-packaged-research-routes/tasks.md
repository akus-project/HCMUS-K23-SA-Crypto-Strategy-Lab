# Tasks

## 1. Packaged routes

- [ ] 1.1 Add failing same-origin tests for catalog, definition and experiment reads and writes. Extend the allowlist and verify query, JSON body, content type and validation response parity. Required checks — `Analyze Code / build`.
- [ ] 1.2 Add failing tests for search start, status, pause and resume. Forward those requests and verify one run ID persists through all actions. Required checks — `Analyze Code / build`.
- [ ] 1.3 Prove unsupported methods and near-match paths reach no upstream, preserve trace and socket routes, and verify upstream failure, timeout and abort behavior without retrying writes. Required checks — `Analyze Code / build`.

## 2. Packaged acceptance

- [ ] 2.1 Run the shipped web image against FastAPI and PostgreSQL. Record successful definition and experiment creation, 202 start, status and pause/resume through the web origin with preloaded data. Required checks — `Analyze Code / integration`, `Analyze Code / web`.
- [ ] 2.2 Remove dead code, temporary files, debug output and abandoned experiments introduced by this change. Verify the scoped diff and retained regression evidence. Required checks — `Analyze Code / build`, `Analyze Code / web`.
