# Historical experiment trace API contract

**Status: approved for isolated local implementation only.** Khoa approved the selected-experiment,
full-90-day trace design direction at 19:43 ICT on 2026-12-12; no approval ID was supplied. This
approval covers implementation and local acceptance of the request contract, bounded queue/storage
design, and chart-consumer behavior below. It does not authorize production/shared databases or
volumes, deployment, merge, unrelated UI work, or a change to the global
`x-ui-approval: changes-requested` status.

## Scope decision

On 2026-12-12 at 16:31 ICT, Khoa selected “Support 90 days before shipping” for issue 12 / task
3.3 (Sentinel `79acc3e417548191bcf5bc458a73f363`). The one-day proposal is rejected. The target is
the full default BTCUSDT 5m range, 2026-01-01T00:00:00Z through 2026-03-31T23:55:00Z inclusive:
25,920 exact, final candles. This was a data-scope decision only; the later scoped approval above
authorizes the local implementation described here. The separate chart-only visual approval and
the global `x-ui-approval: changes-requested` state remain unchanged; see `docs/design/approvals.md`.

## Approved contract

For a completed experiment, let the user request one trace build. Requests for the same experiment
coalesce while a build is active and reuse an immutable artifact once available. A trace runs in
the existing bounded worker host through a separately reviewed trace-job slot; this proposal does
not assume the current search queue accepts trace jobs. Replay never runs in an HTTP handler.
Generate a trace only for the selected experiment, not for every candidate produced by a search.

Routes:

```http
POST /api/experiments/{experiment_id}/trace
GET  /api/experiments/{experiment_id}/trace
GET  /api/experiments/{experiment_id}/trace/pages/{page_index}
```

The POST has no body and requests or reuses a build. The status GET reports `not_requested`,
`pending`, `available`, `unavailable`, or `failed`. The page GET is read-only. None of these
routes accepts a replacement symbol, timeframe, date range, dataset, or page size. `page_index`
is zero-based.

The limit is **25,920 candles per experiment trace**. The exact default range above must contain
all 25,920 expected final candles; the service never shortens it. Smaller ranges are eligible
only when the experiment's complete exact candle sequence is available and verified. No claim is
made that the repository's or current local app's default database already contains this range.

## Trace request and status

Every status response preserves the stored experiment identity and inputs: symbol, timeframe,
inclusive dataset bounds, canonical dataset hash, strategy definition ID/version and parameters,
initial equity, fees, slippage, seed, engine version, and code revision.

- The first POST for a completed experiment within the candle limit returns `202 Accepted` with
  `status: "pending"`, a job ID, and the status URL. It returns without waiting for replay or page
  persistence. Data and provenance checks happen in the worker and can still produce an
  unavailable result.
- A repeated POST for the same queued/running experiment coalesces with that job. A request for
  an already materialized artifact returns `200 OK` with `status: "available"` and its page count.
- If replay proves the experiment cannot be represented exactly, status is `200 OK` with
  `status: "unavailable"`, a stable reason, and no pages.
- A different experiment cannot add another trace job while the single trace slot is
  queued or running. Return `503 Service Unavailable` with a stable `trace_slot_busy` code; do not
  create a waiting backlog. Same-experiment requests continue to coalesce.
- A terminal unavailable result is not a permanent artifact. A later POST may retry after data or
  code is corrected; it must create no duplicate active job. A POST for a failed build similarly
  requests a new attempt generation when the slot is free. A POST for an already available,
  immutable artifact always reuses it.
- If the retained-storage budget cannot reserve the maximum permitted artifact size, return
  `503 Service Unavailable` with `trace_storage_full` before creating a job. Do not evict or
  overwrite any published artifact.

The `unavailable` reasons are:

- `trace_limit_exceeded` — the stored inclusive range contains more than 25,920 candles. Reject
  before queueing or reading candle history.
- `incomplete_history` — the range is invalid, missing candles, out of order, has a different
  timeframe, or contains a non-final candle.
- `dataset_mismatch` — the canonical hash of the complete stored sequence differs from the
  experiment's stored hash, or candle market identity differs.
- `engine_provenance_mismatch` — the engine version or code revision is not verified as
  compatible with the recorded experiment.
- `strategy_identity_mismatch` — the exact persisted strategy definition ID, version, or parameters
  cannot be resolved.
- `trace_artifact_too_large` — one serialized page exceeds 1 MiB or the complete artifact exceeds
  the 16 MiB per-artifact limit.

Unavailable status contains the stored experiment context but no candle or point data. Missing,
unfinished, changed, or unsupported history is never replaced with live candles or another
strategy version. Infrastructure failures, exhausted worker retries, and database errors are
service failures, not `unavailable` results.

The status GET returns `200 OK` with `status: "not_requested"` when no build has been requested,
`202 Accepted` while a build is queued/running, and `200 OK` with the terminal available,
unavailable, or failed status afterward. A terminal `failed` status carries only a stable generic
failure code and no pages. An available status includes the fixed page size, page count, complete
candle bounds, point count, and dataset hash, but no candle or point arrays. `failed` denotes
retry exhaustion or a hard-deadline failure; it is distinct from a verifiable data/provenance
mismatch (`unavailable`).

## Immutable pages

An available artifact contains an immutable candle snapshot and the corresponding trace points.
Candle snapshot pages are keyed by the complete dataset identity (symbol, timeframe, bounds, and
canonical dataset hash) so identical datasets can be shared across experiments. Trace pages are
keyed by experiment ID and reference that exact dataset identity. A page is not visible until all
pages and the completed artifact manifest have been committed. Page rows are insert-only after
publication; a build failure exposes no partial artifact.

The fixed page size is **1,024 candles**. For the 25,920-candle range this yields 26 pages:
indices 0–24 contain 1,024 candles each and index 25 contains the last 320. A page contains:

- `experiment_id` and the complete stored `experiment` identity;
- `dataset_hash`, `page_index`, `page_count`, and `page_size`;
- the ordered candle slice for that page, using the fields and numeric serialization of
  `GET /api/candles` (`volume` remains `null` when unknown; every `is_final` is true); and
- the evaluated trace points whose signal candle is in that page's candle slice.

For the full range, there are exactly 25,919 points. The final candle has no point. A point at a
page boundary may name the following page's first candle as `next_open_time`; it is not duplicated
in that following page. All pages preserve ascending `candle_open_time` order and the same
experiment and dataset identity. Re-reading a page returns the same stored candle and point
values, independent of subsequent changes to the live candle table.

Each point represents only a signal evaluated by the existing backtest engine. `signal` is `BUY`,
`SELL`, or `HOLD`; `indicators` contains the engine-generated snapshot for that candle (empty
object during warmup when no values exist); `position` is `long`, `short`, or `null` at signal
evaluation. Timestamps are UTC RFC 3339 values: `candle_open_time` identifies the signal candle,
`signal_close_time` is its close boundary, and `next_open_time` is the next verified candle open.
Do not synthesize a point for the final candle.

A page GET returns `200 OK` only for a page in a complete available artifact. While its build is
queued/running, it returns `202 Accepted` with status metadata and no candles or points. If the
build is unavailable or failed, it returns that status and no data. A page index outside the
completed artifact returns `404 Not Found`; if no build has been requested, it returns
`409 Conflict` with `status: "not_requested"`. The consumer verifies each loaded page's
`dataset_hash` against the manifest, common identity, page index/count, and candle/point ordering.
The client does not recalculate the canonical candle hash; the worker verifies the complete
dataset before publication.

## HTTP errors

- `404 Not Found` when no completed experiment exists for the UUID, matching the existing
  experiment read behavior, or when a requested page index is outside a completed artifact.
- `409 Conflict` when a page is requested before any trace build has been requested.
- `422 Unprocessable Entity` for a malformed UUID or negative/non-integer page index, following
  FastAPI path validation.
- `503 Service Unavailable` when experiment, candle, strategy, job, or artifact storage cannot be
  reached; a different trace build owns the single slot; or the storage budget cannot
  reserve a build. Return a stable generic service error, without connection details, partial
  pages, or partial candles.

A missing or over-limit trace is not a transport failure: it uses `200 OK` with an unavailable
reason. Pending generation is `202`, not a failed request. Terminal worker failure is represented
by the status resource as `200 OK` with `status: "failed"`. No HTTP handler waits for replay.

## Chart context and rendering boundary

The API does not accept the selected chart's symbol or timeframe. Before requesting a build, the
consumer compares the stored experiment context with the selected chart. If either symbol or
timeframe differs, it shows the context-mismatch state and requests/loads no historical pages on
that chart.

For a matching available experiment, the consumer uses **verified viewport-first loading**. Start
at the newest edge with the final page and its immediately preceding page, at most two requests.
For the default range, this initially loads pages 25 and 24 rather than all 26. Render that loaded
window as a separate historical series labelled “Historical” and explicitly identify its
candle-time bounds and that older pages are not yet loaded. Load the next adjacent page as the user
navigates toward an unloaded edge; all page indices from 0 through `page_count - 1` remain
reachable. The UI must not label the loaded window as the complete 90-day display, hide unloaded
edges, or imply that a failed page is empty market data. The manifest represents the complete
server-verified artifact; the client represents only the pages it has actually verified.

A request to fit the entire 90-day range necessarily reads all 26 pages (about 12.73 MB of
uncompressed JSON in the synthetic measurement). Do not prefetch all pages before first render to
claim a smaller upfront read. Start with the newest two-page window (at most 2 MiB under the
page limit) and load on navigation. If all 26 pages are requested, keep the complete-range
indicator distinct from the currently loaded-page indicator. Use the existing approved v0.2
components and tokens; do not broaden the surrounding UI.

The consumer must not merge historical candles with live candles, even when timestamps match.
Other chart panels and their live subscriptions remain unchanged. On Clear, the selected panel
removes the historical series and resumes its live candle source. On pending, unavailable, failed,
or page-error states, it must not present live candles as experiment data or represent a partial
historical window as the complete trace.

The same-origin web server's experiment proxy allowlist must explicitly support the request and page
routes for the local chart consumer. This does not authorize a production proxy deployment.

## Bounded execution and persistence design

- Build only on an explicit experiment selection; do not materialize traces for every search
  candidate and do not backfill all historical experiments automatically.
- **Compared queue approaches:** (1) An isolated trace-job slot in its own table, dispatched by the
  existing worker host; (2) generalize the search `jobs` table to accept experiment trace jobs.
  Recommend (1): `jobs.run_id` is required and references `search_runs`, its class check admits
  only `search_step` and `candidate_evaluation`, and pause/resume, completion, metrics, and reclaim
  logic are search-specific. Generalizing those invariants is broader and risks changing search
  behavior. The isolated slot uses a separate migration and shared-dispatcher change, leaving
  search-job ownership and lifecycle intact.
- The `trace_jobs` store allows at most one globally queued/running trace build. A
  database uniqueness invariant enforces that cap across API replicas and worker hosts; a
  same-experiment request coalesces with its active job, while a different experiment gets
  `trace_slot_busy` and is not placed in a backlog. An existing artifact is reused. An explicit
  POST after terminal `failed` or `unavailable` may create a new attempt generation only when the
  slot is free.
- Persistence boundaries are: one `trace_jobs` row per experiment, storing its current
  job ID/generation, `queued`/`running`/`succeeded`/`failed` state, attempt count, `run_after`,
  owner, lease expiry, fencing generation, and latest stable result/failure code; a succeeded job
  result is either `available` or `unavailable`. Immutable available-artifact manifests are keyed
  by artifact/experiment; candle snapshot pages are keyed by full dataset identity plus page index;
  trace-point pages are keyed by artifact plus page index. A singleton storage-budget row
  serializes reservations and retained-byte/count accounting. Enforce one active trace globally in
  PostgreSQL, not with an API-process mutex. A new explicit request after terminal
  `failed`/`unavailable` advances the same experiment row's generation; do not retain unlimited
  failed-job history.
- The worker host remains the only scheduler and continues to run one CPU job at a time. Its
  database-backed dispatcher cycles fairly over each eligible class: `search_step`,
  `candidate_evaluation`, and `trace_build`. In one claim transaction, lock a shared dispatch
  cursor, start after the last successfully claimed eligible class, skip classes with no due job,
  claim one job, then persist the cursor. With all three classes continuously eligible, no class
  waits behind more than two other successful claims. The cursor is in PostgreSQL, not worker
  memory, so restarts and multiple worker hosts retain the same arbitration order.
- Trace jobs have no `search_runs` relationship. Search Pause/Resume continues to change only
  search-run and search-job state; pausing does not cancel, complete, or advance a trace job, and
  trace completion never changes search counters or candidate indices. A trace can occupy the
  existing single worker slot for at most its hard deadline, so it can add bounded scheduling
  latency to a resumed search without changing Pause/Resume semantics.
- The current worker uses one `ProcessPoolExecutor` worker. `Future.cancel()` does not stop CPU work
  already executing, so a trace must not rely on that mechanism for its deadline. Run trace work in
  a dedicated, killable spawned process group supervised by the existing worker host, still one
  CPU job at a time. The approved local hard wall-clock deadline is **60 seconds from child start**,
  for the complete history read, verification, replay, encoding, and page staging. This is not a
  measured production limit: the synthetic end-to-end run was about 9 seconds
  on one CPU. At 60 seconds, terminate the process group, allow at most a 2-second cleanup grace,
  then force-kill and reap it before the worker claims more work. Worker/container shutdown must
  also terminate the child process group.
- Lease expiry remains recovery, not a CPU deadline. Reuse the current 30-second lease and
  10-second renewal cadence while supervised trace work runs. Every claim creates a fresh fencing
  token/attempt generation; all staging rows are scoped to it. Deadline handling or lease
  reclamation first invalidates the old token. If lease renewal fails, immediately invalidate the
  token and terminate/reap the child rather than letting it consume CPU until the deadline. The
  final publish transaction succeeds only if the token is still current, the job remains owned and
  unexpired, the deadline has not passed, and every page/count/hash check succeeds. A late or
  restarted worker may not publish using a stale token.
- Retry only transient worker/DB failures and lost leases: at most three total attempts, with the
  existing 5-second and 30-second delays after attempts one and two. A trace retry remains the
  single occupied trace slot while waiting, but is not eligible for dispatch until `run_after`;
  search jobs remain dispatchable during that backoff. Deterministic data/provenance failures become
  `unavailable` without retry. A hard-deadline breach becomes terminal `failed` without automatic
  CPU retry; a later explicit POST can create a new generation. Exhausted transient retries become
  `failed`, with no pages.
- Generate immutable candle snapshot pages shared only by full dataset identity, plus
  experiment-specific trace-point pages. Write generated pages as attempt-scoped staging data;
  page reads cannot see staging rows. Publish the artifact manifest and make its complete page set
  visible in one short, owner-fenced transaction after verifying all rows and the complete
  canonical hash. Failed/stale attempts expose no partial artifact; cleanup may delete only
  unpublished staging rows.
- Enforce the 1 MiB page and 16 MiB artifact limits while staging; abort and clean staging as soon
  as either limit would be exceeded. Bound retained output with a global **256 MiB
  canonical UTF-8 page-payload budget**, at most **256 retained experiment records** (an available
  artifact or latest terminal status), at most **16 MiB per artifact**, and at most **1 MiB per
  page**. Count a shared candle snapshot once by dataset identity and each trace page, manifest,
  and retained status record once. Reserve the full 16 MiB artifact allowance before queueing;
  reject before enqueue with `trace_storage_full` if that reservation or record slot would exceed
  either cap. On successful publication,
  replace the reservation with the exact canonical payload byte count; on failure, release it after
  staging cleanup. These are logical payload limits, not a claim that PostgreSQL relation size
  equals payload size; bounded record/page counts also bound row and index counts. Measure
  physical PostgreSQL overhead in the real-fixture acceptance run before any deployment review.
- At a storage limit, do not evict, overwrite, or automatically delete any published trace or
  shared candle snapshot. Existing status and page reads remain available. New builds fail fast
  with `trace_storage_full` until an explicitly reviewed operator retention action frees capacity.
- Verify experiment identity, exact final candle coverage, canonical dataset hash, engine
  provenance, and strategy identity before publishing pages. Persist one reusable immutable candle
  snapshot per exact dataset identity and per-experiment trace pages. Publish the completed
  manifest only after every page is committed; failed builds expose no partial data.
- Existing experiments have no trace artifact. Generate a requested old experiment only if its
  exact candles and provenance still verify; otherwise report unavailable. No bulk backfill is in
  scope. Synthetic estimates for retroactive generation are about 9 seconds per selected
  experiment on one CPU, or approximately 15 minutes for 100 and 75 minutes for 500 serial builds.
  These are projections from one synthetic DB/API run, not deployment guarantees.

## Feasibility evidence and limits

All full-range timings below used deterministic synthetic data in a disposable Docker setup with
an internal-only network, no production credentials, one CPU, and a 512-MiB limit. The validator
image was `sha256:4aebcbf31e59847c6b862e20f21e2bd89be4be11236b0697ab6600de1c31f5ed`; PostgreSQL
18.1 was `sha256:cc9f4143a8d2fa8cf3749d0cb4d26ecf2d53a77a2ac807e9ebd67ae22426221a`. The fixture
contained 25,920 final BTCUSDT 5m candles from 2026-01-01T00:00Z at five-minute intervals, with
`close = 60000 + (i % 2000) / 10`, `open = close`, `high = close + 1`, `low = close - 1`, and
`volume = 10`. The existing `GET /api/candles` route was called through `httpx.ASGITransport`;
response rows were converted back to the domain candle model and their computed hash matched the
seeded sequence. Strategy definitions and experiment inputs used by replay were synthetic
in-memory records; no real experiment row, strategy repository read, or trace endpoint was
exercised. This is an isolated synthetic DB/API test, not evidence that the actual default range
is present in a project database.

- Loading that fixture through the existing candle route took 0.79–1.23 seconds and returned
  4,411,585 bytes. A 25,920-candle trace request is not currently implemented.
- Optimized `trace_experiment` replay took 4.45–5.25 seconds across bounded one-CPU runs. In a
  same-pass comparison, ordinary simulation took 3.42–3.44 seconds; simulation with the signal
  observer took 4.52–4.89 seconds, an observed 1.08–1.47-second increment. Captured points
  matched replay points exactly. These are synthetic timings, not multi-process capacity evidence.
- Materializing the full JSON response produced 12,725,382 bytes and took 2.20–2.51 seconds.
  Its isolated full-response script peaked at 176,200 KiB RSS. The selected-only replay/page-write
  run took 1.23 seconds to load the API history, 5.245 seconds to replay, 2.172 seconds to encode
  pages, and 0.386 seconds to insert them into temporary PostgreSQL tables; total measured work
  was about 9.0 seconds and peak process RSS was 126,848 KiB. A first-page SQL join took 13 ms.
  This is not a public HTTP response or browser consumer measurement.
- With 1,024-candle pages, a serialized candle-plus-point page averaged 489,598 bytes and peaked
  at 503,356 bytes; all 26 pages were about 12.73 MB total JSON. Temporary PostgreSQL 18.1 tables
  holding the 26 JSONB candle pages and 26 JSONB trace pages used 491,520 bytes and 794,624 bytes
  respectively in `pg_total_relation_size` (1,286,144 bytes combined, about 1.23 MiB). This
  includes those temporary tables' indexes/TOAST but not a future manifest, foreign keys, or
  final-schema overhead. Reusing one candle snapshot across experiments is an estimate based on
  the selected design's identity key; it has not been implemented.
- In an actual local browser tab, a same-origin request for the full default range received
  `400 missing or unfinished candle`. There is no public trace endpoint, full-range
  project DB fixture, or trace chart consumer to measure. No browser full-range fetch/render
  timing, API-server concurrency, multi-worker behavior, production-like DB layout, or real-data
  storage footprint is available. Do not present synthetic results as those measurements.

### Reproducible real-market fixture procedure

For an isolated browser acceptance run, obtain the official Binance Spot monthly BTCUSDT 5m
archives from [Binance's public-data repository](https://github.com/binance/binance-public-data):

```bash
for month in 2026-01 2026-02 2026-03; do
  name="BTCUSDT-5m-${month}.zip"
  url="https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/${name}"
  curl -fSLO "$url"
  curl -fSLO "${url}.CHECKSUM"
  sha256sum -c "${name}.CHECKSUM"
  sha256sum "$name"
done
```

Extract the CSVs only after checksum verification. Record and pin the three archive SHA-256 values
and resulting canonical `dataset_hash` in the isolated test-run evidence; compare each downloaded
archive to the reviewed pin as well as its sidecar. Binance notes that archives can be revised when
data issues are found; do not silently follow a changed archive. Fail a pinned fixture check on a
checksum change until the new source bytes and canonical hash are reviewed.

Before seeding a disposable PostgreSQL database, verify UTC open times start at
`2026-01-01T00:00:00Z`, advance exactly 300 seconds with no duplicates or gaps, and end at
`2026-03-31T23:55:00Z`; expected monthly row counts are 8,928 for January, 8,064 for February,
and 8,928 for March (25,920 total). Validate BTCUSDT/5m identity, OHLCV numeric constraints, and
each kline's close time equals its open time plus 299,999 milliseconds; mark only these fully
closed historical candles final; then verify ordered range coverage and the computed canonical
hash. Store and exercise this real public market data only in a separate disposable database and
browser-acceptance environment, without changing shared Compose services/volumes; do not commit
the downloaded archives or use production credentials. This real-data fixture is distinct from
the deterministic synthetic benchmark above. The archives have not yet been downloaded or tested
through a trace endpoint/browser consumer.

The selected-only design avoids adding observer and persistence work to every candidate. The
rejected all-candidate same-pass alternative would capture exact points but add 1.08–1.47 CPU
seconds per 25,920-candle evaluation before page encoding and persistence. A GET handler that
replayed on demand would put about 4.5–5.25 seconds of replay plus full-response serialization
on the chart request and return 12.73 MB; it does not meet the nonblocking API constraint. The
selected-only background build is the approved bounded approach for local implementation.

## Approved implementation decisions and alternatives

The selected-experiment scope and full 90-day range are approved; neither is reopened here. These
implementation choices are in scope for isolated local work:

- Use the separate one-active trace-job slot in the existing worker host rather than generalizing the
  search-specific `jobs` table; the shared, database-backed round-robin dispatcher must preserve
  the stated Pause/Resume isolation.
- Use the supervised 60-second hard deadline, 2-second kill grace, attempt fencing, and
  transient-only 5/30-second retry policy.
- Enforce the 256 MiB / 256 retained-record / 16 MiB artifact / 1 MiB page retention limits,
  reservation behavior, and no-eviction rule.
- Keep 1,024-candle immutable pages and use explicitly partial, verified viewport-first loading
  within the scoped chart approval.
- Require the pinned official Binance fixture and the acceptance tests below before claiming
  full-range runtime readiness. No real-data browser evidence exists yet.

## Acceptance tests

These are required implementation and local acceptance tests; none is evidence of completion until
the corresponding run results are recorded:

- **Real input completeness:** download the three official monthly archives, verify their
  `.CHECKSUM` SHA-256 sidecars, pin the archive hashes, and validate exact monthly/total row counts,
  5-minute UTC ordering, no gaps or duplicates, final status, OHLCV constraints, and canonical
  dataset hash before importing into disposable PostgreSQL.
- **Idempotency and single slot:** concurrent requests for one experiment coalesce to one active
  job; a different experiment while the slot is queued/running or in retry backoff gets
  `trace_slot_busy` and creates no queued row; an available artifact is reused; a new attempt after
  terminal failure cannot create duplicate active work.
- **Fairness and search isolation:** with all three classes eligible, multiple worker connections
  claim in round-robin order without starvation. Pause while trace work is active changes only the
  requested search run; trace work does not advance its candidate index/counters. A paused search
  remains paused; Resume continues from its existing next candidate after fair dispatch.
- **Hard deadline and fencing:** a deliberately non-terminating CPU child is stopped by the
  60-second deadline and force-killed within the 2-second grace; the worker does not claim more
  work until it is reaped. Lease expiry, worker/container restart, and a late first attempt cannot
  publish after a replacement attempt owns a new fencing token.
- **Retry and atomic publication:** transient worker/DB failures retry at 5 and 30 seconds and fail
  after three total attempts; deterministic history/provenance mismatches do not retry; deadline
  expiry is terminal. Crashes during staging expose no pages, and a final transaction publishes
  the manifest only when every expected page and the full dataset hash verify.
- **Budget behavior:** test reservation and byte/count limits at exact-boundary and over-limit
  values, including cleanup of failed staging. At capacity, a new POST fails before enqueue; every
  previously published page remains byte-for-byte readable and no automatic eviction occurs.
- **Viewport-first browser behavior on real candles:** initially request only pages intersecting a
  viewport-sized historical window, with at most two requests in flight; verify page identity and
  ordering before display, and show the loaded time bounds separately from the complete manifest
  range. Navigating reaches the first and last page without gaps. A delayed, failed, out-of-order,
  or wrong-context response never appears as a complete trace or as live market data. Record
  initial bytes/time and full-range bytes/time separately; the 12.73 MB synthetic response is only
  a comparison baseline.
- **Storage reality:** on the pinned real fixture, record per-page payload bytes, canonical total
  bytes, `pg_total_relation_size`, worker and browser peak memory, and page fetch/render timings.
  These physical measurements must be recorded for review before any deployment consideration.

## Remaining boundaries

- The approval is limited to isolated local implementation and verification. It does not authorize
  production/shared database or volume use, deployment, merge, unrelated UI work, or changing the
  global UI approval status.
- Keep OpenSpec/GitHub task checkboxes unchanged for this local run. Do not commit the downloaded
  Binance archives or raw fixture, push, or open a PR.
- Preserve existing live candle behavior on every unselected panel. Never replay inside a GET
  handler or substitute live candles for experiment history.
