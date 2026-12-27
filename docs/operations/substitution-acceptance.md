# Issue #64 substitution acceptance

Status: tasks 2.1–2.3 are checked against the first exact-head
[Analyze Code run 52095755540](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52095755540)
at `0b6b57b605aafb8da51dc0c52dc889edf9d293fe`: all seven required
jobs passed. This report and the task tracker changed afterward, so their
final tracking commit requires its own exact-head CI verification.

## Revision and boundaries

Branch `test/64-substitution-acceptance` starts at merged main
`99672ed9fb85e1c9156594d7f83532b1526b5822`. It reuses #77's MACD,
candidate-source registry and recorded normalization. The proposed additions
are integration tests, a bounded child-process test driver and documentation.
Changed-file inventory before task-checkbox updates:
`backend/tests/integration/test_substitution_acceptance.py`,
`backend/tests/integration/substitution_worker.py`,
`docs/operations/substitution-acceptance.md`, and
`openspec/changes/verify-research-release/design.md`.
Review with `git diff --name-only 99672ed9 -- backend/src web/src migrations
.github` (empty) and `git status --short` (which also shows untracked
new tests). No `backend/src/lab/backtest/engine.py`,
`backend/src/lab/backtest/evaluation.py`, or
`backend/src/lab/leaderboard/ranking.py` edit is in this batch.
No downstream engine, evaluator, ranking, provider implementation or UI product
change is intended. API algorithm selection is not claimed: alternate-source
runs enter through the existing versioned durable queue contract.

## Local attempts retained

Disposable project: `csl64-substitution`. Credentials are generated locally and
not included in this report. Evidence directory:
`C:\Users\ADMIN\AppData\Local\Temp\opencode\issue64-substitution-20261227`.
The local override `isolated.yaml` is retained in that directory (outside
Git); it replaces API port with `127.0.0.1:18066:8000`, removes DB
published ports, mounts the existing `scripts/pre_v2_offline_api.py` as
the API command, disables news collection for the worker/validator and
assigns `10.252.0.0/24` to the isolated Compose network. The web mapping
is `127.0.0.1:15176:4173`; packaged web never started because its build
failed. A clean reproduction requires an unused subnet/ports, the override
shown here, and locally generated secrets:

```powershell
$d = Join-Path $env:LOCALAPPDATA 'Temp\opencode\issue64-substitution-20261227'
$secrets = 1..3 | ForEach-Object {
    [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(24)).ToLowerInvariant()
}
@("DB_ADMIN_PASSWORD=$($secrets[0])", "DB_PASSWORD=$($secrets[1])",
  "DB_MIGRATION_PASSWORD=$($secrets[2])") | Set-Content (Join-Path $d 'disposable.env')
$c = @('-p', 'csl64-substitution', '--env-file', (Join-Path $d 'disposable.env'),
       '-f', 'docker-compose.yml', '-f', (Join-Path $d 'isolated.yaml'))
docker compose @c --profile tools build validator api worker migrate
docker compose @c up -d --wait db
docker compose @c up -d --no-build --wait --wait-timeout 90 api
docker compose @c --profile tools run --rm --no-deps `
  --volume "${d}:/evidence" validator /app/.venv/bin/python -m pytest `
  tests/integration/test_substitution_acceptance.py -v -p no:cacheprovider `
  -o junit_family=legacy --junitxml=/evidence/substitution.xml
```

The override's content (create `$d/isolated.yaml` before the commands):

```yaml
services:
  db:
    ports: !reset []
  api:
    ports: !override
      - "127.0.0.1:18066:8000"
    volumes:
      - ./scripts/pre_v2_offline_api.py:/acceptance/offline_api.py:ro
      - acceptance-feed:/benchmark/feed:ro
    command: ["python", "/acceptance/offline_api.py"]
    environment:
      PYTHONPATH: /app/src
  worker:
    environment:
      NEWS_COLLECTOR_ENABLED: "false"
      GEMINI_API_KEY: ""
  web:
    ports: !override
      - "127.0.0.1:15176:4173"
  validator:
    environment:
      NEWS_COLLECTOR_ENABLED: "false"
      GEMINI_API_KEY: ""
volumes:
  acceptance-feed:
networks:
  default:
    ipam:
      config:
        - subnet: 10.252.0.0/24
```

- Clean-main backend baseline: 289 unit tests passed in 77.46 seconds using
  the existing Docker validator image, a read-only checkout mount, no network
  and `python -m pytest tests/unit -q -p no:cacheprovider`.
- Initial packaged build failed in the unchanged web build: 48 passed,
  6 failed, 7 worker errors, only 54 tests reported. Retained:
  `baseline-build.log`.
- One isolated retry of the unchanged web build failed: 99 passed, 25 failed,
  124 tests reported. Failures include five-second test deadlines and
  real-time proxy bounds (10,795 and 8,360 ms versus a 7,000 ms limit).
  Retained: `baseline-web-isolated.log`. No test deadlines, assertions,
  worker settings or CI workflows were changed.
- Docker's automatic address pool was exhausted. Existing networks were
  inspected without removal; the disposable project's external override uses
  unused subnet `10.252.0.0/24`.
- Disposable PostgreSQL, migrations and packaged offline API became healthy.
  The first focused run passed alternate-generator continuation and provider
  parity; MACD failed at bitwise equality of stored versus in-memory trade
  floats (52.6315789473684 versus 52.63157894736842).
  Retained: `substitution-first.log` and `substitution-first.xml`.
  The comparison now follows the existing queue replay test: exact trade
  identity/timestamps/reasons, strict trade count and numeric comparison at
  `rel=1e-12, abs=1e-12`.
- The second focused PostgreSQL/API run passed all three tests in 35.45 seconds.
  It used `python -m pytest tests/integration/test_substitution_acceptance.py -v
  -p no:cacheprovider -o junit_family=legacy
  --junitxml=/evidence/substitution-second.xml` in the scoped validator.
  Retained: `substitution-second.log` and `substitution-second.xml`.
  The MACD composite produced two trades, return `-0.5263157894736842`,
  and dataset hash
  `158cb73982ba9a3bbbc9e6ab38dfcf91c16198ad49e5d968ab6aedf2fd407751`.
  Its packaged Python source revision was
  `f0f78c52c0b1f7dbe1f44a91383e26a75c7a0872f8f47b347de329c2c6afef9a`.
  The alternate source paused after candidate 0 in process 10, resumed
  from cursor 1 in distinct process 14, and completed 4/4 candidates;
  the random source completed 4/4 in process 18. All four matching
  candidate identities had equal stored metrics, trades and leaderboard
  scores/eligibility. These are container-local PIDs, not host PIDs.
  The second provider normalized 500 one-minute records into the same
  100 final five-minute chart bars as the recorded Binance adapter, with
  identical HTTP chart and 98-trade backtest payloads. The normalized
  dataset hash was
  `f68b8c6064051b248796e13d3908428e949fd536f5b01920be513c17b54ee108`.
  Full asserted outputs are retained as XML properties, not copied into
  this report.
- Browser observation: the unchanged `web/server.mjs` serving the unchanged
  host-built UI at `http://127.0.0.1:15176/` proxied same-origin requests to
  the packaged API at `127.0.0.1:18066`. In desktop Chromium,
  `GET /api/candles` for `2032-01-01T00:00:00Z` through
  `2032-01-01T08:15:00Z` returned HTTP 200 and 100 final five-minute bars,
  from `(10,20,9,19,50)` to `(12,13,8,9,50)`.
  `POST /api/experiments` with the same interval, MA(1,2), 1,000 initial
  equity and zero fees/slippage (`persist=false`) returned HTTP 200,
  dataset hash
  `5205772123a96e33329355fa1177136cec2cbcfde6ea299992c062c68fc3f08d`
  and 98 trades. Browser network capture confirmed both HTTP 200 responses.
  The UI's default date range is 2026 and returned 400 on this
  fixture-only database; no assertion that the UI rendered 2032 bars is
  made. The browser observation validates same-origin delivery, not a
  production provider or a new UI behavior.
- Sequential Docker validator gates against the isolated PostgreSQL/API,
  with the unchanged host-built web server forwarded as
  `WEB_BASE_URL=http://host.docker.internal:15176`:
  `ruff check --no-cache` passed; `ruff format --check --no-cache` passed
  for 119 files; `lint-imports --no-cache` kept both import contracts
  over 105 files/492 dependencies; `mypy --no-incremental` passed
  for 71 source files; `pytest tests/unit -q -p no:cacheprovider`
  passed 289 tests in 63.76 seconds; and
  `pytest tests/integration -q -p no:cacheprovider` passed 112 tests
  with 3 pre-existing skips in 220.65 seconds. Logs:
  `gate-ruff-check.log`, `gate-ruff-format.log`,
  `gate-import-contracts.log`, `gate-mypy.log`, `gate-unit.log`,
  `gate-integration.log`. The Docker web image itself was not available.
- The initial docs run failed on six links to `web/` because the manual
  validator invocation omitted the volume `make docs` adds. Retained:
  `gate-docs.log`. Re-running with read-only
  `${root}/web:/workspace/web:ro` validated local Markdown links
  in 182 files; retained `gate-docs-with-web.log`.
  `openspec validate --specs --strict` passed 8/8 specs, and
  `openspec validate --changes --strict` passed 16/16 changes.
- The pinned Trivy filesystem scan (`--scanners vuln,secret --ignore-unfixed
  --severity HIGH,CRITICAL --exit-code 1 --quiet`) exited zero; it reported
  zero high/critical vulnerabilities in the Python and npm lockfiles.
  Retained: `gate-security.log`. The earlier npm install's low-severity
  report is not a high/critical Trivy finding.
- `docker compose ... build api worker migrate` built all three unchanged
  backend images; retained `gate-backend-build.log`. The full `make build`
  equivalent remains red because the unchanged Docker web build failed.

## Outstanding gates

### Docker timing investigation

Read-only diagnostics after the two web failures showed 8 Docker CPUs,
8,184,819,712 bytes of VM memory and CPU pressure `some avg10=88.88`
with load averages `60.72 54.66 64.84`. Memory pressure was near zero
(`some avg10=0.00`). Windows attributed 459% CPU to `vmmemWSL` in
the same diagnostic sample. A read-only Ubuntu process listing failed
with `Wsl/Service/WSAETIMEDOUT`. These observations support CPU contention
in WSL as a contributor; they do not identify the competing process or
exclude a test defect. Raw sample: `resource-diagnostics.txt`.

After explicit approval, the seven running containers were recorded in
`before-restart-containers.txt`, Docker Desktop was stopped normally,
`wsl --shutdown` succeeded and Docker Desktop was started. The restart
command itself timed out after 300 seconds during startup, but an
independent `docker info` succeeded and all seven previously running
containers returned healthy. No volumes were deleted or global resource
setting changed. CPU pressure immediately after restart remained high:
load `71.86 41.87 17.26` and `some avg10=86.86`; the restart did not by
 itself resolve contention. No test concurrency, deadline or assertion
 was changed.
After restart a read-only Ubuntu process listing succeeded; it showed many
concurrent Python/Uvicorn processes and container shims, plus a native Docker
daemon. Their owners/projects are not established and none was stopped.
A third unchanged web build after restart failed: 120/124 tests passed,
four timed out at five seconds in `App.test.tsx` and
`Backtest.test.tsx`. Retained: `post-restart-web-build.log`.
The Docker web gate has not passed locally, and further identical
retries are not presented as evidence. The named exact-head CI checks
remain necessary to determine whether the batch is acceptable.
The unchanged Windows-host web pipeline passed `npm ci --prefer-offline`,
`npm run lint`, `npm run format:check`, `npm run typecheck`,
`npm run test` (124/124 tests, 12/12 files, 36.06 seconds) and
`npm run build` (Vite stage 1.93 seconds). Host Node was v24.11.0,
versus the Dockerfile's v24.22.3, so this is supporting comparison evidence,
not a controlled same-runtime reproduction or a replacement for Docker/CI.
Logs are `host-ci.log`, `host-lint.log`, `host-format-check.log`,
`host-typecheck.log`, `host-test.log` and `host-build.log`.
Install reported one low-severity vulnerability; the build reported a
chunk-size warning. Neither prompted a dependency or configuration change.

## Tracking-head CI and poll-test synchronization

At tracking head `7a1e43a6b9f08ad2e1d8283b5a018521252dd86c`,
[Analyze Code run 52096559386](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/52096559386)
passed six required jobs and failed `integration` in the Docker web build:
123/124 web tests passed. The unchanged `Backtest.test.tsx` stale-poll test
could not find Resume after the streamed `running` response completed; the
failure was not in PostgreSQL. Rendering Resume does not itself establish
that the polling effect has disposed its pending request. The test now waits
for every observed poll request's abort signal before completing the stream;
it retains both Resume and paused assertions and makes no product edit.

Before this synchronization, eight isolated host runs and a full 124/124
host suite passed, while a local unchanged Docker build failed 122/124 on
`App.test.tsx`'s five-second deadline and `server.test.mjs`'s seven-second
elapsed bound. After synchronization, six isolated runs and sequential host
lint, format, typecheck, 124/124 tests and build passed. The local Docker
build still failed 123/124 on the unchanged `server.test.mjs` elapsed bound
(7,749 ms against 7,000 ms). Neither deadline nor test concurrency was
changed. Passing exact-head CI for the fix commit remains necessary.
GitHub issue #64 was restored to main's 7/15 checklist pending merge;
this branch's task tracker still records the first passing seven-job run.

The focused suite, Docker backend gates, OpenSpec validation, docs link check
and scoped browser payload observation passed. The packaged Docker web build
failed locally; do not report that gate as passing. Exact-head CI for the
test-synchronization commit is pending. This report does not establish tasks 2.7–2.8,
an independent operator rehearsal, issue closure or release readiness.
