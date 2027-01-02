# Issue #63 runtime sentiment acceptance

Recorded acceptance for issue #63 tasks 2.2-2.4: a genuine SEC Press Releases article through
collection, pinned local FinBERT inference, stored PostgreSQL rows and stored API readback; real
runtime feed and model outages while chart reads and a technical backtest continue; and cleanup.

The approved invocation and asset delivery are documented in the
[local runbook](../../operations/local-runbook.md#run-the-pinned-sentiment-pass-issue-63-tasks-1223)
and [sentiment runtime](../../operations/sentiment-runtime.md). Real-model evidence below is
separate from deterministic fixtures; fixture coverage is listed at the end.

## Environment and approved runtime

- Host: Ubuntu 24.04.4 LTS in WSL2, Docker 29.5.3, Intel Core i5-11400H, 4 vCPU, 12,971 MiB
  visible memory.
- Runtime image: approved `csl-issue63-sentiment:local`
  (`sha256:dc2bc410a1374f79aeb293573993010a58bb0c4ae0c0ec2696188d5ba3379ec1`) with the #63 pins
  (`torch==2.16.0` CPU, `transformers==5.27.1`, `ProsusAI/finbert@4556d13015211d73dccd3fdd39d39232506f3e43`,
  mapping `v1`) and the prepared 418 MB read-only model cache mounted at `/models`.
- Database: disposable isolated Compose project `csl63`, PostgreSQL 18.1, migrated to the branch
  schema; never a live deployment. The approved one-shot invocation was run through the `sentiment`
  Compose service with the read-only cache mount and `HF_HOME=/models`, `HF_HUB_OFFLINE=1`.
- The live SEC feed was fetched at `2027-01-01T12:36Z` with the approved provider and
  `CryptoStrategyLab/0.1 (news-collector)` requester identity. No article text, credentials, or raw
  feed URL was printed by the operator report.

## Task 2.2 - genuine article collection, inference, stored API readback and News window

Operator pass output (`docker compose --profile sentiment run --rm sentiment`, exit code 0):

```json
{"status": "completed", "collection": [{"provider": "sec_rss", "fetched": 25, "stored": 25, "status": "completed", "failure_category": null}], "classification": {"attempted": 25, "classified": 25, "unclassified": 0, "failed": 0, "failure_categories": []}}
```

Stored rows after the pass:

- `news_items`: 25 rows, 25 distinct `(source, url)` identities; 0 rows carried a `BTCUSDT`/`ETHUSDT`
  tag because none of the 25 live SEC summaries contained a BTC/ETH keyword on this date (the two
  crypto-related SEC releases used generic "crypto assets" wording and are stored with an empty
  `related_coins` list per the deterministic keyword rule).
- `sentiment_results`: 25 rows, 25 distinct `(news_id, model_version, score_mapping_version)` keys
  (zero duplicate keys); label counts NEGATIVE 10 (mean confidence 0.8175, mean score -0.7842),
  NEUTRAL 14 (mean confidence 0.8789, mean score 0.0000), POSITIVE 1 (mean confidence 0.9174, mean
  score 0.9019). Every row records
  `ProsusAI/finbert@4556d13015211d73dccd3fdd39d39232506f3e43` and `v1`.
- Example genuine stored article: "SEC Charges Broad Street Capital Markets, Its CEO, and Head
  Trader, and SRN Advisors and Its Co-Founders in $68 Million Fraud Scheme"
  (`https://www.sec.gov/newsroom/press-releases/2026-137-sec-charges-broad-street-capital-markets-its-ceo-head-trader-srn-advisors-its-co-founders-68-million`),
  `related_coins: {}`, label `NEGATIVE`, confidence `0.7107774615287781`, score
  `-0.6810071989893913`, model version pinned above, mapping `v1`.
- Another stored article, "SEC Publishes Updated Market Statistics, Highlighting Increases in
  Proceeds Raised From IPO and Follow-On Offerings", was classified `POSITIVE` with confidence
  `0.9173756837844849` and score `0.901879696175456`.

Stored API readback against the running API (`GET /api/news`, `GET /api/sentiment`,
`GET /api/sentiment/distribution`; `window=2000000`; both supported coins; all HTTP 200):

| Coin | `/api/news` | `/api/sentiment` | `/api/sentiment/distribution` |
| --- | --- | --- | --- |
| `BTCUSDT` | `total_count=0`, `unclassified_count=0`, `items=[]`, `last_crawl_time=null` | `item_count=0`, `score=0.0`, `label=NEUTRAL`, `model_version=ProsusAI/finbert@4556d13015211d73dccd3fdd39d39232506f3e43`, `score_mapping_version=v1`, empty `input_hash=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `item_count=0`, all counts and percentages `0` |
| `ETHUSDT` | `total_count=0`, `unclassified_count=0`, `items=[]`, `last_crawl_time=null` | `item_count=0`, `score=0.0`, `label=NEUTRAL`, pinned version IDs, empty-window `input_hash` | `item_count=0`, all counts and percentages `0` |

The empty News windows are reported honestly rather than filled with fixture or neutral rows: the
live SEC feed on this date produced no BTC/ETH-tagged article, while 25 genuine articles and
classifications are stored. Reconciliation: pass `classified=25` equals stored result keys `25`;
pass `unclassified=0` equals the API windows' `unclassified_count=0`; API distribution counts sum
to `0` for each empty coin window and stored classification rows have zero duplicate keys.

The opt-in real acceptance test
`backend/tests/integration/test_news_real_inference_acceptance.py` (requires
`SENTIMENT_MODEL_CACHE`, `LAB_NEWS_ACCEPTANCE=1`, the `sentiment` extra, and a disposable database;
skipped, never passed, otherwise) ran against the same live SEC feed and pinned local cache inside
the sentiment runtime image with read-only source and cache mounts. It collected 25 live SEC
articles, ran real FinBERT inference, recomputed the selected article's probabilities and verified
stored confidence/score/label equality, then read `/api/news`, `/api/sentiment` and
`/api/sentiment/distribution` through the API boundary. Result: **1 passed in 10.59 s** (the
BTC/ETH-empty-window branch ran because the live feed had no coin-tagged article). Earlier fixture-
only runs and setup retries are not counted as real inference.

## Task 2.3 - approved invocation and independent feed/model outage isolation

Approved invocation: [local runbook](../../operations/local-runbook.md#run-the-pinned-sentiment-pass-issue-63-tasks-1223)
documents `make build`, the read-only `SENTIMENT_MODEL_CACHE` mount, and
`docker compose --profile sentiment run --rm sentiment`; the report, exit codes, empty/failure
distinctions, and stored behavior are recorded there.

### Fixture integration coverage (deterministic, no external calls)

`backend/tests/integration/test_news_collection.py::test_feed_and_model_outages_preserve_stored_results_during_charts_and_backtests`
blocks a feed failure and a model failure while a live API chart read and technical backtest
succeed; it asserts existing classification rows remain unchanged, the new article stays
unclassified under model failure, and a later healthy pass classifies it exactly once with zero
duplicate keys. Focused news integration run on a clean disposable database: **10 passed**.

### Real runtime outage trials (approved sentiment image and cache)

- **Feed unreachable (fast failure)**: baseline `sentiment_results` row hash
  `63c2d81877f8180250504734033b8f6b` (25 results, 25 unique keys). With proxy
  `HTTP(S)_PROXY=http://127.0.0.1:9` the operator reported:

  ```json
  {"status": "failed", "collection": [{"provider": "sec_rss", "fetched": 0, "stored": 0, "status": "error", "failure_category": "provider_unreachable"}], "classification": {"attempted": 0, "classified": 0, "unclassified": 0, "failed": 0, "failure_categories": []}}
  ```

  Stored result count and row hash after the outage were identical (`25|25|63c2d81877f8180250504734033b8f6b`).
  Exit code for a failed pass was verified as `1` using the same unreachable-proxy path.

- **Feed timeout during chart read and technical backtest**: a hanging proxy container held the
  provider request to the 10-second deadline. While the pass was blocked, the live API returned
  `GET /api/candles` HTTP 200 with 5 candles and `POST /api/experiments` HTTP 200 with
  `trade_count=2`. The pass then reported:

  ```json
  {"status": "failed", "collection": [{"provider": "sec_rss", "fetched": 0, "stored": 0, "status": "error", "failure_category": "provider_timeout"}], "classification": {"attempted": 0, "classified": 0, "unclassified": 0, "failed": 0, "failure_categories": []}}
  ```

- **Model assets unavailable and recovery**: with an empty read-only cache directory, the pass
  stored 25 new SEC articles and reported:

  ```json
  {"status": "partial", "collection": [{"provider": "sec_rss", "fetched": 25, "stored": 25, "status": "completed", "failure_category": null}], "classification": {"attempted": 25, "classified": 0, "unclassified": 25, "failed": 25, "failure_categories": ["model_assets_unavailable"]}}
  ```

  Database counts after the outage: 25 news items, 0 sentiment results, 25 unclassified (no
  invented neutral prediction). Re-running with the approved read-only cache produced:

  ```json
  {"status": "completed", "collection": [{"provider": "sec_rss", "fetched": 25, "stored": 0, "status": "completed", "failure_category": null}], "classification": {"attempted": 25, "classified": 25, "unclassified": 0, "failed": 0, "failure_categories": []}}
  ```

  Recovery stored 25 results for the 25 canonical articles with 0 duplicate keys; the feed dedupe
  stored 0 new rows. The fixture integration test additionally verifies pre-existing stored
  classification rows are byte-for-byte retained during a model outage.

## Task 2.4 - cleanup and retained regression evidence

- The change adds only `backend/src/lab/news/run_once.py`, the `sentiment` image target/dependency
  extra and Compose profile, focused unit/integration tests, the opt-in real acceptance test, and
  the runbook/runtime/acceptance documentation. No temporary probes, debug output, placeholder
  predictions, or abandoned experiments are included in the diff.
- Existing PR #69 RSS/Gemini worker loop behavior is unchanged; the one-shot operator pass is not
  wired into the scheduler, API, or UI. No schema or public API change was added.
- Required checks (`Analyze Code / integration`, `Analyze Code / web`, `Analyze Code / docs`,
  `Analyze Code / lint`) and their run URL are recorded in issue #63 and `tasks.md` after the
  pushed revision passes.
