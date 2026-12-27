# Worker Health Implementation Plan

**Goal:** Make worker liveness/readiness reflect the running worker instead of an unrelated
database connection. The user approved the Unix-socket contract and 2s/20s limits.

**Architecture:** Add standard-library health state and a Unix-socket responder owned by the
worker event loop. Existing `--check` reads readiness; `--check-live` reads liveness.
Worker database operations supply freshness evidence; dispatch/database phases become stale
after 20 seconds, while CPU execution is separately identified and lease renewals supply
database evidence. Probes finish within 2 seconds. Shutdown immediately disables readiness.

**Spec:** operations delta spec and active design decision 12.
**Tech stack:** Python 3.12, asyncio, Unix sockets, existing psycopg/pytest/Compose.

## Constraints and review focus

- No dependency, migration, HTTP port, schema change, candidate hard deadline, or logging repair.
- Preserve existing trace termination, job fencing/retries, candidate draining, and API liveness.
- Startup is not ready until the worker completes initialization and a queue operation.
- Missing/stopped worker, stale evidence, lost lease, stalled dispatch, and database failure
  must not be reported ready. A separate database connection cannot prove readiness.
- Idle and legitimately busy workers remain ready with fresh evidence; a lease renewal must
  not hide a stalled dispatch/database phase.
- Bound the local protocol and probe timeout; close connections and remove the socket on exit.
- Reject an already-listening socket before startup and recover a socket left by a dead process;
  a second worker must not replace the first worker's probe.
- New files: `lab/worker_health.py`, unit and PostgreSQL-backed worker-health tests, this plan,
  and the requested seven-gap tracker. Reuse existing worker and trace test patterns.
- Reject a heartbeat file because of stale-file/process-identity handling. Replace the
  database-only worker probe rather than retaining a second competing readiness implementation.

## Action items

- [x] Agent: write regression tests, run them against unchanged implementation, and retain RED evidence.
- [x] Agent: implement health state/protocol, worker lifecycle wiring, and CPU-wait instrumentation
  in `search/orchestration.py`; keep queue behavior and scheduling unchanged.
- [ ] Agent: verify real idle worker, SIGSTOP/SIGCONT recovery, unavailable database/stalled
  query, shutdown/socket cleanup, and independent API liveness. Focused worker/trace suites passed;
  full aggregate gates remain blocked by frontend test timeouts.
- [x] Agent: update the existing foundation probe test to launch a real worker; do not weaken it.
- [x] Agent: update operations delta spec/design/runbook and the seven-gap Agent/Human tracker.
- [ ] Agent: run unit/integration suites and lint/type/spec/docs gates in isolated Ubuntu/Docker;
  obtain independent review and record any blocked checks. Results are in the issue-13 tracker;
  independent review and required Actions checks remain pending.
- [ ] Agent: resolve review findings for dead-owner socket restart, trace-child database stalls
  versus CPU work, and shutdown while a queue claim is in flight; test each failure path.
- [x] Human: review the resulting change and authorize commit, push, and PR publication on
  2026-12-19; merge remains separately unauthorized.
- [ ] Agent: after authorization, publish and record required passing `CI / integration`,
  `CI / unit`, `CI / lint`, and `CI / docs` evidence. Task 3.15 remains unchecked.

## Execution constraints

Use the existing isolated worktree at verified merged main `fbad2f4`. A prior fetch failed
with a Windows TLS handshake error; this worktree is based on the verified `origin/main`
reference at `fbad2f4`. The user authorized commit, push, and PR publication on 2026-12-19;
merge remains unauthorized.
