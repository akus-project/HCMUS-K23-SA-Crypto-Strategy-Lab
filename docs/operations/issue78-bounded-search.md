# #78 bounded-search verification record

This report supplements, rather than repeats, the [#64 historical and
recorded-source baseline](pre-v2-benchmark.md). The #64 W=1 observations
describe one in-flight candidate per run; they are **not** measurements of the
new indexed W=1 path or a prediction of W=4 throughput. The baseline's
three-worker/two-run, 100-candidate results were 34.50, 34.40 and 35.60
seconds for 200 completed results, on its recorded host. Do not combine
those timings with the different local #78 fixture below to claim speedup.

## Reproducibility and isolation

- Branch base: `origin/main` at `9c8bf939af689cb77f898469f03d5ab494a0c5c0`.
- WSL Ubuntu with Docker Desktop's Linux engine; `COMPOSE_PROJECT_NAME=csl78-bound`
  confines containers and data to this worktree. Docker had exhausted its
  automatic bridge pools; only this project got `csl78-bound_default` on
  `10.250.78.0/24`. Published ports bind `127.0.0.78`, leaving the other
  stacks' loopback bindings untouched.
- From the repository root:

  ```sh
  COMPOSE_PROJECT_NAME=csl78-bound make setup
  COMPOSE_PROJECT_NAME=csl78-bound HOST_BIND_IP=127.0.0.78 \
    docker compose up -d --wait --wait-timeout 90 db api
  COMPOSE_PROJECT_NAME=csl78-bound HOST_BIND_IP=127.0.0.78 \
    docker compose --profile tools run --rm --no-deps validator \
      /app/.venv/bin/python -m pytest \
      tests/integration/test_search_queue.py -q -p no:cacheprovider
  ```

  The first `make setup` built backend images but failed on five concurrent
  web-test latency/timeouts (five failed, 119 passed); that initial web build
  is **not** a passing gate. A later `make lint` failed while building web
  (seven failed, 117 passed); a separate web build also failed (12 failed,
  112 passed), including multiple 5-second
  Vitest timeouts. No web files were changed. The web/lint/build gates remain
  open; these runs are not evidence of a passing build.

  With no concurrent build, host Node 24.11.0 / npm 11.21.1 installed from
  the lockfile with `npm ci`, then ran `npm test`: **124/124** passed on this #78
  worktree and **124/124** on a detached, clean `origin/main` at `9c8bf93`.
  `git diff --exit-code origin/main HEAD -- web` and the unstaged web diff
  were empty. The host result and matching source bytes narrow the failure
  to the Docker/local execution conditions; they do not replace a passing
  Docker build or the seven exact-head remote checks.

  A direct complete PostgreSQL run used `docker compose --profile tools run
  --rm --no-deps validator /app/.venv/bin/python -m pytest
  tests/integration -q -p no:cacheprovider`, bypassing the Compose web-build
  prerequisite: **127 passed, 3 skipped, 3 failed**. The dashboard smoke
  test had no web service; the trace provenance test used an API image built
  before these changes; the unchanged trace-worker readiness test failed.
  After rebuilding only `api`, `worker`, and `migrate` and recreating the API,
  the provenance test passed. A production `npm run build` succeeded on the
  host. Serving its actual `dist/` in the isolated Docker network (without
  running the failing Docker web build) made the dashboard smoke test pass.
  These are targeted repros, **not** a complete passing integration gate.

  The unchanged trace-worker readiness test failed again in isolation. Its
  worker log records startup several seconds after the trace POST; the test
  sleeps a fixed 21 seconds against a 20-second freshness threshold. The
  worker, health code, trace implementation and test are byte-identical to
  `origin/main`; the timing failure remains unresolved locally and is not
  attributed to a #78 backend product change without further evidence.
  The subsequent full direct integration rerun, with the rebuilt API and the
  isolated server serving the unchanged production web bundle, finished
  **129 passed, 3 skipped, 1 failed** in 245.62 seconds. Its sole failure
  was `test_trace_child_database_stall_fails_readiness_while_liveness_stays_up`.
  This is a red local full integration gate, not a passing one; the #78
  search integration fixtures passed in that run.
  A later standalone unit run reported **299 passed, 1 failed**: the
  unchanged `test_trace_deadline_force_kills_and_reaps_the_child_process_group`
  timed out waiting 10 seconds for a spawned child to become ready. A
  focused integration attempt overlapped this unit run and exited before
  a pytest summary; it is **not** counted as a passing focused gate.
  Retried sequentially, without competing tests: focused search/API/migration
  integration **36 passed** in 38.75 seconds and complete backend unit
  **300 passed** in 72.52 seconds. These do not erase the prior failed
  complete integration or Docker web-build gates.
  OpenSpec strict validation passed 8 current specs and 16 changes.
  Backend `ruff check`, `ruff format --check` (120 files),
  `lint-imports` (2 contracts), and `mypy` (71 files) passed through the
  isolated validator. Host web ESLint, Prettier, TypeScript, Vitest 124/124,
  and Vite production build passed without source changes. Trivy found
  zero high/critical vulnerabilities in the two lockfiles; the docs link
  check validated 185 Markdown files. These scoped checks are distinct from
  `make lint`, `make typecheck`, `make build` and `make web`, whose Docker
  web-build prerequisite has not passed locally.

The isolated PostgreSQL stack was first initialized at migration `0010`, then
upgraded in place to additive `0011`; the integration migration check ran
`upgrade head` twice and checked the revision and runtime-role privileges.
No production data or sibling project volumes were reset.

## Correctness fixtures

- `test_parallel_reservation_is_bounded_and_shared_between_two_runs` reserves
  indices 0–3 for each of two concurrent runs and dispatches alternating
  candidates; `test_parallel_global_cap_frees_only_expired_or_completed_leases`
  checks the G=2 valid-lease ceiling. Serial opt-out bypasses that cap.
- `test_parallel_completion_stages_out_of_order_without_exposing_experiments`
  finishes index 1 before index 0; no experiment or tested progress exists at
  the gap, and exactly two indexed experiments appear after the prefix
  completes. A new-connection/coordinator fixture checks staged recovery
  without asserting an operating-system process restart.
- Ordered failure/no-improvement discards higher indices, and a mid-window
  duration fixture keeps only the accepted prefix and records the deadline.
  Restarted acceptance checks that a result evaluated before the cutoff
  remains accepted and a result evaluated after it is discarded.
  Progress reports reserved, evaluated, accepted, discarded and accepted-failed
  counts without conflating reservation with evaluation.
- Pause with two outstanding leases drains without refill; an expired owner
  after pause/resume cannot stage; a changed candle dataset fails before an
  experiment. A real slow computation after lease reclaim is rejected and
  emits `parallel_candidate_stale_compute` with elapsed compute seconds.
- `test_expired_parallel_lease_does_not_deadlock_a_locked_pause_run` reproduces
  contention between reclaim and a locked run. Reclaim skips that run and
  retries after its transaction instead of waiting behind the pause lock.
- `test_frozen_indexed_w1_w4_produce_same_metrics_and_trades` uses the same
  three version-pinned strategies, recorded seed 17, pinned candle hash and
  fees for W=1 and W=4; it completes W=4 in reverse order and compares the
  three persisted metrics and ordered trade tuples to W=1, as well as the
  best score and `max_candidates` stop. Its first two indexed candidates
  have identical stored metrics in both completion orders; leaderboard
  tie-breaking is separately checked by `test_leaderboard_ties_use_return_drawdown_then_completion`
  and `test_documented_score_is_sixty_six_and_final_ties_use_stable_id`,
  while `test_each_bounded_stop_condition_has_a_reason` checks the
  no-improvement threshold. This fixture checks parity, **not** performance
  or a physical three-worker process pool.

## Follow-up verification and task traceability

The follow-up fixture
`test_parallel_worker_process_crash_recovers_expired_lease_without_duplicate_acceptance`
starts an actual `lab.worker` subprocess after admitting indices 0 and 1.
It observes index 0 claimed with attempt 1 while a PostgreSQL candle-table
lock holds the evaluation, kills that operating-system process, waits for its
lease to expire, releases the lock and starts a different worker process.
The replacement recovers the same indexed job on attempt 2, completes index 1
on attempt 1, and leaves exactly two accepted experiments and no duplicate
acceptance. The stored candle hash is checked before either worker starts.
This closes the earlier **process-restart evidence** gap; the older
new-connection/coordinator fixture remains separately identified above.

`test_serial_opt_out_retains_legacy_dispatch_without_parallel_global_cap`
now pins one indexed run with a valid lease at G=1 while two newly created
serial runs still claim their own work. The indexed and serial run windows
remain distinct in storage. This proves new serial admission remains available
beside an indexed run; it does **not** prove that older worker binaries can
process indexed runs or that a migration downgrade is safe. The rollback
sequence below remains mandatory.

| Task | Direct evidence | Required checks |
| --- | --- | --- |
| 1.1 | `test_parallel_reservation_is_bounded_and_shared_between_two_runs`, `test_parallel_global_cap_frees_only_expired_or_completed_leases`, `test_concurrent_dispatch_is_unique_and_round_robin` | `Analyze Code / unit`, `Analyze Code / integration` |
| 1.2 | `test_parallel_completion_stages_out_of_order_without_exposing_experiments`, `test_parallel_terminal_failure_stops_in_index_order_and_discards_staged_suffix`, `test_frozen_indexed_w1_w4_produce_same_metrics_and_trades` (explicit tied-metrics assertion), `test_leaderboard_ties_use_return_drawdown_then_completion`, `test_documented_score_is_sixty_six_and_final_ties_use_stable_id`, `test_each_bounded_stop_condition_has_a_reason` | `Analyze Code / unit`, `Analyze Code / integration` |
| 2.1 | `test_parallel_deadline_preserves_prefix_and_discards_unfinished_suffix`, `test_restarted_acceptance_discards_result_after_duration_cutoff`, `test_parallel_status_separates_reservation_evaluation_and_acceptance` | `Analyze Code / unit`, `Analyze Code / integration` |
| 2.2 | `test_parallel_pause_drains_two_leases_without_refilling`, `test_parallel_expired_owner_cannot_stage_after_pause_and_resume`, `test_duration_preserves_active_time_across_pause_and_resume`, `test_parallel_changed_dataset_fails_before_staging_an_experiment`, and the actual worker process-restart fixture above | `Analyze Code / integration` |
| 2.3 | `test_frozen_indexed_w1_w4_produce_same_metrics_and_trades`, `test_serial_opt_out_retains_legacy_dispatch_without_parallel_global_cap`, and the two-run packaged-worker trial below. Audited `queue.py` and `orchestration.py`: the legacy branch is still used for serial opt-out; no disposable probes or dead single-window-only branch were identified for removal. | `Analyze Code / integration`, `Analyze Code / build` |

PR #94 head `9b828a4b154e5ae412363d48fdf89afb9fa42fd9` passed
[Analyze Code run 52168902674](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52168902674):
`spec`, `lint`, `unit`, `integration`, `build`, `web`, `docs`. That run
predates the two follow-up test edits and is **not** their exact-head gate.
PR #95's first head `58bb96283b81a2a17cbefa164f0295a1e16219fc`
passed all seven named jobs in
[Analyze Code run 52173815349](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52173815349).
The strengthened tied-metrics assertion on the second head
`59998228e153024638c2cf04d8c028b5d89492e2` passed all seven jobs in
[Analyze Code run 52174915657](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52174915657).
The tracker-only follow-up still requires a final exact-head run.
The local `tasks.md` now marks 5/5 verified against the code, runtime
fixtures and second-head checks. Per the follow-up instruction, remote issue
#78 was **not** edited: its Implementation Checklist remains 0/5, so the
trackers intentionally disagree until the issue is synchronized by the user
after the follow-up merges. The issue is still open; this record is not an
archive or closure.
On the follow-up worktree, the two targeted integration tests passed (2/2).
A focused search/API/service/migration run passed 39/39 after an earlier
38-passed/1-failed attempt; the existing out-of-order fixture that failed
once passed in isolation and on the rerun. Do not conceal that intermittent
local failure. `make setup` built the backend and started the isolated
PostgreSQL/API stack but the unchanged Docker web build failed on 12/124
Vitest tests under local timing pressure. A separate run including the web
smoke test was 42 passed/1 failed because that web service was absent.
`make unit` passed 300/300; `make docs` validated links in 185 files;
isolated validator `ruff check`, `ruff format --check` and source `mypy`
passed (60 source files). `openspec validate
"v2-bound-parallel-search" --type change` passed.
Direct `mypy` over the integration test file is not the configured typecheck
target and reported existing test-file errors; the configured source gate
and the follow-up exact-head CI must be reported separately.

## Packaged API and worker acceptance

Using the existing isolated PostgreSQL database, packaged backend images,
three actual worker containers, deterministic 120-candle fixture, seed 42,
and the same pinned hash
`c76829724552a46fd3a1fe62291634d98f4934fc8bfdaff7ab46de11d91e22d3`,
the existing `scripts.pre_v2_search` driver submitted two concurrent
11-candidate runs per window. One isolated trial per window, no repeated
throughput trial. The API for each indexed trial was started explicitly
with `docker compose run -d --no-deps -e SEARCH_CANDIDATE_WINDOW=1|4 api`;
the driver used `API_BASE_URL` for that isolated API. PostgreSQL confirmed
the four new runs stored windows 1, 1, 4, 4 and each finished with tested
11, `max_candidates`, and next-reserved index 11. Each window produced
22 distinct experiments, 22 succeeded candidate jobs, zero failed or
remaining jobs, and zero discarded candidate jobs.

| Stored window | Elapsed for 22 | Completed/s | Chart/API p95 | Observed DB wait |
| --- | ---: | ---: | ---: | ---: |
| W=1 | 4.714 s | 4.667 | 0.118/0.130 s | 0 s |
| W=4 | 5.324 s | 4.132 | 0.363/0.165 s | 0.904 backend-s estimate |

During W=4, a one-shot `docker stats --no-stream` sampled the three
workers at 94.64, 103.4 and 103.1 MiB, and 2.09%, 34.48% and 24.89%
CPU respectively; this is a sample, not peak memory or process count.
The raw driver JSON is retained locally outside the repository under
`C:\Users\ADMIN\AppData\Local\Temp\opencode\issue78-benchmark\indexed-w1.json`
and `indexed-w4.json`. Earlier `w1.json`/`w4.json` trials used a Compose
API that did **not** inherit the window environment variable: PostgreSQL
confirmed those were serial controls, not indexed comparisons. No speedup
is claimed; in this single small local trial W=4 was slower.

## Rollback and limitations

An unset `SEARCH_CANDIDATE_WINDOW` creates legacy serial runs. An explicit
value 1–4 is pinned on each new run; `SEARCH_GLOBAL_ACTIVE_EVALUATIONS`
accepts 1–8 and defaults to 8. The latter limits valid PostgreSQL leases for
the indexed path, not actual CPU already spent by a worker whose lease expired.
Each deployed worker already claims one job at a time and owns a
`ProcessPoolExecutor(max_workers=1)`; the candidate handler waits for timeout
cleanup before claiming again. Logged stale compute time is **not** a global
physical-process semaphore.

For rollback, stop admitting parallel runs, drain or fence all active parallel
indices, confirm no indexed queued/running jobs can be claimed, and **only
then** deploy older workers. Disabling the window affects new runs only; it
does not convert a stored parallel run to legacy execution. Keep migration
`0011` installed while any indexed run or staged outcome remains. Existing
experiments and serial history remain readable. A direct database downgrade
with active indexed rows is not a safe rollback.

No #79 outbox, projector, broker or different ranking rule is involved.
Neither these small frozen fixtures nor the #64 synthetic/historical baseline
establish a W=4 throughput advantage, a strict G-CPU cap, a hosted SLO or
100,000 evaluations/day.
