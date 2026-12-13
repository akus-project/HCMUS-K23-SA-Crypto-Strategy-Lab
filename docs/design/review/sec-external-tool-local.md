# Local SEC metadata tool

This candidate keeps SEC ingestion outside the installed `lab` package and leaves the replay
engine, guard, lockfile, and runtime Dockerfile unchanged. It reuses the RSS parsing, bounded
request, and insert-on-conflict approach from the separate SEC candidate without changing it.
Placing the code in `lab.news` was rejected because legacy provenance hashes that package.

The metadata-only tool stores source, title, canonical URL, publication time, and first-seen time.
It makes one bounded request and never fetches article content. Its output counts parsed feed
items, not newly inserted rows. Migration `0008_news_metadata` follows `0007_historical_trace`;
it is an alternative to, not a merged chain with, the replay-fingerprint candidate's `0008`.

After configuring a disposable local database and applying migrations, the one-shot command is:

```sh
docker compose --profile tools run --rm --no-deps validator \
  /app/.venv/bin/python -m sec_news.ingest --user-agent "$SEC_NEWS_USER_AGENT"
```

This command contacts SEC and requires network access and a requester-identifying User-Agent.
It was not run against SEC during local verification; tests use synthetic data and mocked
transport. The validator mounts `backend`, so this is a local one-shot tool, not a packaged
production service or an automatically scheduled process.
