# Tasks

## 1. Private materialization and delivery

- [ ] 1.1 Add two-owner same-context rank and revision fixtures, scope visible/shadow projection and reads by committed owner; verify tie/null parity and no foreign count/page/watermark. Required checks — `Analyze Code / integration`, `Analyze Code / unit`.
- [ ] 1.2 Reconcile legacy and new owner context across duplicate/out-of-order/unknown result pointers and projector restart; verify experiment lookup remains available and rank cannot borrow another owner's revision. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
- [ ] 1.3 Add failing expired/replayed/foreign WebSocket ticket fixtures, implement one-use authenticated handshake and subscription/reconnect checks; verify shared candle events contain no private data. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [ ] 1.4 Restrict research status/rank hints to the owner and use authorized REST refetch; verify #80 single-writer/PG fallback does not publish another owner's results. Required checks — `Analyze Code / integration`, `Analyze Code / web`.

## 2. Closure

- [ ] 2.1 Remove superseded global research subscriptions, temporary probes, dead code and debug output; verify exact-head parity and rollback evidence. Required checks — `Analyze Code / lint`, `Analyze Code / docs`, `Analyze Code / build`.
