# Tasks

## 1. Private materialization and delivery

- [x] 1.1 Add two-owner same-context rank and revision fixtures, scope visible/shadow projection and reads by committed owner; verify tie/null parity and no foreign count/page/watermark. Required checks — `Analyze Code / integration`, `Analyze Code / unit`. Evidence — PR #108, [Analyze Code run 53081313534](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53081313534), head `109516a`.
- [x] 1.2 Reconcile legacy and new owner context across duplicate/out-of-order/unknown result pointers and projector restart; verify experiment lookup remains available and rank cannot borrow another owner's revision. Required checks — `Analyze Code / integration`, `Analyze Code / build`. Evidence — PR #108, [Analyze Code run 53081313534](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53081313534), head `109516a`.
- [x] 1.3 Add failing expired/replayed/foreign WebSocket ticket fixtures, implement one-use authenticated handshake and subscription/reconnect checks; verify shared candle events contain no private data. Required checks — `Analyze Code / unit`, `Analyze Code / integration`. Evidence — PR #108, [Analyze Code run 53081313534](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53081313534), head `109516a`.
- [x] 1.4 Restrict research status/rank hints to the owner and use authorized REST refetch; verify #80 single-writer/PG fallback does not publish another owner's results. Required checks — `Analyze Code / integration`, `Analyze Code / web`. Evidence — PR #108, [Analyze Code run 53081313534](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53081313534), head `109516a`.

## 2. Closure

- [x] 2.1 Remove superseded global research subscriptions, temporary probes, dead code and debug output; verify exact-head parity and rollback evidence. Required checks — `Analyze Code / lint`, `Analyze Code / docs`, `Analyze Code / build`. Evidence — PR #108, [Analyze Code run 53081313534](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/53081313534), head `109516a`.
