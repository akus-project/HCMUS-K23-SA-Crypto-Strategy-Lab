# Proposal

## Why

The project needs a platform that can add, combine, backtest, and rank crypto trading
strategies without rewriting the system for every new strategy, data source, search
method, or sentiment model. The brief evaluates software architecture rather than trading
profitability, so the first change must establish the module boundaries, contracts, and
verification loop that every later feature builds on.

## What Changes

- Establish a Python/FastAPI modular monolith with two runtime roles: an HTTP/WebSocket API and a
  background worker.
- Ingest normalized market data for BTCUSDT and ETHUSDT: 1m base candles aggregated to
  5m, 15m, 1h, and 4h, with historical backfill, a live Binance stream, reconnect, and
  gap recovery.
- Add a realtime dashboard with up to four independent charts per screen, volume, and
  trade selection that highlights entry and exit markers.
- Add a strategy plugin contract and registry, four built-in strategies (MA, RSI,
  Bollinger Bands, Support/Resistance), composite strategies with selectable combination
  policies, and versioned strategy definitions.
- Add long/short, single-position backtesting with configurable fees and slippage, net
  profit or loss, documented metrics, and reproducible experiment records.
- Add a bounded random search loop over strategy combinations and parameters, with
  explicit stop conditions and progress reporting.
- Add a leaderboard keyed by symbol, timeframe, and dataset, ranked by a documented score
  with a Top-K view, raw metrics, and sortable views.
- Add a news pipeline with a provider port, normalized news storage, a pretrained sentiment
  classifier, sentiment snapshots, sentiment distribution, and a sentiment strategy.
- Add Postgres persistence, a durable job queue, structured logs and metrics, and GitHub
  Actions verification.

**Out of scope:** real-money order execution, authentication and multi-user accounts,
additional exchanges, domain-guided, genetic, Bayesian, or LLM-based search, stop loss, take profit,
trailing stop, position sizing, leverage, SMC and Wyckoff strategies, microservices, Kafka
or Redis, runtime model training, and a mobile client.

## Capabilities

### New Capabilities

- `market-data`: historical backfill, live stream normalization, candle aggregation,
  reconnect, and gap recovery for supported symbols and timeframes.
- `realtime-dashboard`: four independent charts, per-chart timeframe selection, volume,
  overlays, trade selection, and live updates without a page reload.
- `strategy-engine`: the strategy plugin contract, registry, built-in strategies,
  composite strategies, combination policies, and versioned definitions.
- `backtesting`: long/short single-position simulation, configurable fees and slippage,
  trade simulation, net profit or loss, metrics, and reproducible experiment records.
- `strategy-search`: candidate generation, bounded search loop, stop conditions, and
  progress reporting.
- `leaderboard`: per-context ranking, documented scoring, raw metrics, sortable views, and
  a Top-K view.
- `news-sentiment`: news provider abstraction, normalized news storage, sentiment
  classification, sentiment snapshots, sentiment distribution, and a sentiment strategy.

### Modified Capabilities

None. This is the first change and no capabilities exist yet.

## Impact

This change introduces the Python/FastAPI backend, React/TypeScript dashboard, Postgres schema,
Binance integration, and GitHub Actions workflows. There is no existing application code
or spec to migrate. The change is intentionally large for a greenfield bootstrap; it will
be implemented as a walking skeleton plus phased increments so each architectural
boundary is proven before the next module is added.

## Assumptions

- Shorting is simulated on spot data. Funding, liquidation, and margin are out of scope
  for this change and must be documented as simplifications.
- News ingestion starts with one English RSS provider. Additional providers implement the
  same port without changing downstream modules.
- The leaderboard score formula is documented and configurable; raw metrics remain
  available so a different ranking can be applied without re-running backtests.
- Live Binance is the demo data path. A recorded-candle replay adapter exists for
  deterministic tests and CI, not as a second demo path.

## Verification

The PR3 workflow implements `CI / spec`, `CI / lint`, `CI / unit`, `CI / integration`,
`CI / build`, `CI / web`, and `CI / docs`. All seven passed on 2026-12-01 in [Actions
run 46565138639](https://github.com/akus-project/HCMUS-K23-SA-Crypto-Strategy-Lab/actions/runs/46565138639).
Local checks run in Ubuntu/Docker. Business implementation tasks still require their
named passing Actions jobs and capability-specific evidence.
