# Issue #63 — offline one-pass slice and approval gate

Base: `7c1ce3d0921827039a78461e957a137bba2f0b3b` (merged PR #74),
with [PR #69](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/pull/69)
already present. This slice adds a separately invoked
`python -m lab.news.run_once` path; it does **not** replace PR #69's
five-minute RSS/Gemini worker loop or change provider, API, UI, scheduler,
strategy, schema or deployment. `run_once` accepts injected existing
provider, store and analyzer ports. The CLI selects the approved SEC RSS
metadata/summary source and the local-only FinBERT adapter. It writes
collection rows before inference; the CLI's autocommit connection
commits each insert independently. It performs one bounded RSS request
(10-second timeout, 2 MiB response limit), then attempts at most 100
pending classifications. JSON counts distinguish
empty input, provider error, partial classification and success; no
exception text or credential is printed. Its `unclassified` field counts
attempted items without a *new* classification, not the entire backlog.
A retry can classify pending items after a previous model failure; the
same canonical article preserves first-seen time. A missing local model
asset is a failure, **never a fixture prediction**.

## Reproducible offline verification

At the base revision above, the first implementation commit is
`ccb1005` (one-shot module and failure-first unit tests). The remaining
fixture/integration commits build on it; no CI result is claimed for
these local checks. Local focused results on 2026-12-26:

| Check | Result |
| --- | --- |
| `pytest backend/tests/unit/test_news_run_once.py backend/tests/unit/test_news_collection.py backend/tests/unit/test_news_sentiment.py -q -p no:cacheprovider` | 30 passed, offline |
| New one-pass and as-of PostgreSQL tests plus existing repository and sentiment integration tests | 5 passed, offline; disposable native PostgreSQL 18 on loopback |
| `ruff check` and `ruff format --check` on the four changed Python files | passed |
| `scripts/check_docs.py --root .` | 147 Markdown files valid |
| `openspec validate connect-runtime-news-sentiment --type change`; strict specs and changes | change valid; 8 specs and 9 changes passed |

For the Windows-only PostgreSQL run, set `DATABASE_URL` to an isolated
disposable database and run the following with this worktree's backend
package on `PYTHONPATH`. Psycopg async requires the selector loop on
Windows; **do not** alter shared test settings to mask that platform
constraint:

```python
import asyncio
import pytest

asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
raise SystemExit(pytest.main([
    "backend/tests/integration/test_news_run_once.py",
    "backend/tests/integration/test_news_as_of_replay.py",
    "backend/tests/integration/test_news_collection.py::test_news_repository_persists_deduplicates_and_filters",
    "backend/tests/integration/test_news_sentiment.py",
    "-q", "-p", "no:cacheprovider",
]))
```

The disposable cluster was initialized without credentials and exposed
only on `127.0.0.63:55463`. The initial backgrounded startup shell timed
out before printing a final success line; a direct `pg_ctl status` and
listener check later confirmed postmaster PID 22068 at that address and
no second cluster was started. The first Alembic upgrade failed because
the native cluster lacked the Compose roles (`role "lab_app" does not
exist`). After creating two **NOLOGIN** roles, `lab_app` and
`lab_migrator`, migration succeeded; these roles are not an application
authentication or Compose-bootstrap verification. The first pytest
invocation failed under Windows's default event-loop policy; the
selector policy above then passed all five tests. The test transaction
rolls back fixture rows. No API was started, so the existing
provider-outage/chart/backtest integration test was **not rerun**. The
disposable cluster directory is retained as evidence after the scoped
graceful stop. None of these setup retries or fixture results is model
inference.

Run only after the explicit runtime/asset approval below, with a
separately created disposable database and approved read-only model
cache. `DATABASE_URL` must be supplied privately; do not put it in
logs, this document or Git. The command's exit code is 0 for completed
or genuinely empty passes and 1 for partial or failed passes. Offline
tests inject `FixedSentimentAnalyzer` and an `httpx.MockTransport` feed;
they perform **no real inference** or external requests.

## Requirements and remaining evidence

| Task | This slice | Still needed for completion |
| --- | --- | --- |
| 1.1 | Unit and isolated-PostgreSQL tests exercise the new operator boundary, canonical duplicates, unchanged first-seen timestamp, 100-item pending cap, empty feed, timeout and retry. | Required `Analyze Code / unit` and `integration` checks on a pushed revision; no checklist change yet. |
| 1.2 | No packaging or weights were added. | Explicit approval and reproducible image, model/tokenizer asset verification, revision/attribution, actual cold-start and memory measurements, `build`/`lint` checks. |
| 1.3 | Fixture-only stored version, score, confidence, failure and retry without duplicates. | A real local inference pass and required CI checks. |
| 2.1 | Fixture-only as-of exclusive lower/inclusive upper cutoffs, late crawl exclusion, stable repeat hash, changed eligible input and model-version substitution. | Required CI checks and runtime review. |
| 2.2 | No real article/model/API/UI walkthrough. | Real collected item → real inference → stored API and News readback, `integration`/`web` checks. |
| 2.3 | Existing `test_provider_outage_does_not_block_charts_or_backtests` checks one feed outage with technical endpoints; one-pass timeout and model retry are fixture-only. | Approved operator invocation and independent model-outage chart/backtest recovery demonstration, `integration`/`docs` checks. |
| 2.4 | Diff scoped to one-shot module, its tests and this decision record. | Final review/cleanup, `lint`/`integration`/`docs` checks. |

## Packaging decision proposed for Khoa, **not approved or applied**

- **Source and license:** the [source decision](../../architecture/decision-gates.md)
  approves SEC Press Releases RSS public-domain metadata and summaries
  (not full-article scraping). [ADR-005](../../architecture/adr/005-sentiment.md)
  identifies `ProsusAI/finbert` model/tokenizer commit
  `4556d13015211d73dccd3fdd39d39232506f3e43`,
  Apache-2.0 model and `transformers`, BSD-3-Clause `torch`. Before
  redistribution, verify the exact upstream revision's files, model
  card/license, package licenses and notice/attribution text; ADR
  intent alone does not grant packaging approval. The current shared
  default RSS User-Agent is generic; before a real SEC invocation,
  approve a requester-identifying contact convention. Do not encode
  private contact information in this branch or silently invent
  another configuration surface.
- **Proposed runtime pins for compatibility review only:** Python 3.12
  (existing), `torch==2.6.0` CPU-only wheel and
  `transformers==4.49.0`, with resolved transitive wheels locked and
  their hashes reviewed on the target Linux platform. No dependency
  manifest/lockfile or model cache was changed. These are *candidate
  pins*, not an installed or compatibility-tested runtime.
- **Asset size and delivery proposal:** do not commit weights. Stage
  the exact revision's model and tokenizer in a read-only, SHA-256
  verified local cache outside the application image; no runtime
  download (`local_files_only=True`). Provisional acceptance ceiling:
  **1 GiB total cached assets**, including weights and tokenizer.
  The exact upstream byte count and per-file SHA-256 are **not yet
  verified** without an authorized artifact fetch; reject the release
  if the inventory differs from the approved manifest. Budget an
  independently limited worker, not the API or backtest pool.
- **Proposed measurable resource gates, not measured claims:** cold
  start (fresh worker to first successful classification) at most
  **120 seconds** and worker peak resident memory at most **4 GiB**
  on an approved CPU-only demo host, one concurrent model pass, with
  timed local asset load and recorded peak RSS. If those budgets do not
  fit the host, revisit the model/runtime decision rather than silently
  enabling an external API.
- **Trade-off:** local FinBERT honors the OpenSpec pinned-local-model
  gate and permits offline deterministic artifact control but adds a
  large CPU/memory and license-delivery review. PR #69's Gemini path
  avoids local weights but requires a key, network and potentially
  paid calls, and is **not** a substitute for issue #63's local-model
  acceptance. Keep PR #69 intact; request a separate design/approval
  decision before changing its activation or making it part of the
  one-shot operator pass.

**Decision request:** approve or revise the candidate pins, exact model
and tokenizer license/attribution, measured asset inventory/delivery
and host resource budgets **together** before any package edit, asset
download, live provider call or real-model claim. All seven
`connect-runtime-news-sentiment` tasks and issue #63 checklist items
remain unchecked without the required CI and real-inference gates.

**@JakeConal handoff (coordinate with Long):** keep PR #69's
periodic/Gemini route unchanged. First secure Khoa's approval for the
candidate local-model delivery and resource contract and the SEC
requester identity, confirm exact upstream bytes/licenses and pin the
runtime separately. Then exercise the one-shot command with an approved
feed and genuine local model, collect versioned stored readback and News
evidence, demonstrate feed and model outage isolation while technical
work continues, and run all named Actions checks. Real inference,
packaging, real runtime outage isolation, API/UI readback evidence and
CI remain open. Do not mark fixture-only 1.3/2.1 tests, setup retries or
an empty News window as genuine inference.
