import { useEffect, useMemo, useRef, useState } from "react";

import { readJson } from "../api";
import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "../market/chartContext";
import {
  contextCandles,
  lastCandleOpen,
  normalizeCandle,
  TIMEFRAME_MILLISECONDS,
  type Candle,
  type StoredTrade,
} from "../market/marketData";
import { BacktestChart } from "./BacktestChart";

interface Metrics {
  total_return: number;
  net_pnl: number;
  win_rate: number;
  max_drawdown: number;
  trade_count: number;
  profit_factor: number | null;
  sharpe_ratio: number | null;
}

interface LeaderboardEntry {
  experiment_id: string;
  symbol: SupportedSymbol;
  timeframe: SupportedTimeframe;
  dataset_start: string;
  dataset_end: string;
  strategy_definition_id: string;
  strategy_version: number;
  parameters: Record<string, unknown>;
  metrics: Metrics;
}

interface ExperimentDetails {
  id: string;
  inputs: {
    symbol: SupportedSymbol;
    timeframe: SupportedTimeframe;
    dataset_start: string;
    dataset_end: string;
    dataset_hash: string;
    strategy_definition_id: string;
    strategy_version: number;
    parameters: Record<string, unknown>;
    initial_equity: number;
    fees_bps: number;
    slippage_bps: number;
    seed: number | null;
  };
  metrics: Metrics;
}

interface CreatedExperiment {
  id: string;
  metrics: Metrics;
  dataset_hash: string;
}

const DEFAULT_START = "2026-01-01";
const DEFAULT_END = "2026-03-31";
const TRADE_PREVIEW_LIMIT = 100;
const CHART_CANDLE_LIMIT = 200;

function formatPercent(value: number | null) {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function formatNumber(value: number | null, digits = 2) {
  return value === null ? "—" : value.toFixed(digits);
}

function formatMoney(value: number | null) {
  return value === null
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
      }).format(value);
}

function strategyLabel(entry: LeaderboardEntry) {
  const parameters = entry.parameters;
  if ("period" in parameters)
    return `RSI · period ${String(parameters.period)} · v${entry.strategy_version}`;
  if ("fast_window" in parameters && "slow_window" in parameters)
    return `MA · ${String(parameters.fast_window)}/${String(parameters.slow_window)} · v${entry.strategy_version}`;
  return `Strategy ${entry.strategy_definition_id.slice(0, 8)} · v${entry.strategy_version}`;
}

function tradeReturn(trade: StoredTrade) {
  const notional = trade.entry_price * trade.quantity;
  return notional === 0 ? 0 : trade.pnl / notional;
}

function tradeDuration(trade: StoredTrade) {
  const minutes = Math.max(
    0,
    Math.round(
      (Date.parse(trade.exit_time) - Date.parse(trade.entry_time)) / 60_000,
    ),
  );
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

export function Backtest() {
  const [symbol, setSymbol] = useState<SupportedSymbol>("BTCUSDT");
  const [timeframe, setTimeframe] = useState<SupportedTimeframe>("5m");
  const [start, setStart] = useState(DEFAULT_START);
  const [end, setEnd] = useState(DEFAULT_END);
  const [capital, setCapital] = useState("1000");
  const [fees, setFees] = useState("0");
  const [slippage, setSlippage] = useState("0");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [details, setDetails] = useState<ExperimentDetails | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [trades, setTrades] = useState<StoredTrade[]>([]);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [selectedTradeIndex, setSelectedTradeIndex] = useState<number | null>(
    null,
  );
  const [loading, setLoading] = useState(true);
  const [resultLoading, setResultLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const runController = useRef<AbortController | null>(null);

  const context = useMemo(() => {
    if (!start || !end || start > end) return null;
    const startTime = Date.parse(`${start}T00:00:00.000Z`);
    const endTime = Date.parse(`${end}T00:00:00.000Z`);
    if (!Number.isFinite(startTime) || !Number.isFinite(endTime)) return null;
    return {
      symbol,
      timeframe,
      start: new Date(startTime).toISOString(),
      end: lastCandleOpen(end, timeframe),
    };
  }, [symbol, timeframe, start, end]);

  const selectedEntry = entries.find(
    (entry) => entry.experiment_id === selectedId,
  );
  const selectedTrade =
    selectedTradeIndex === null ? null : (trades[selectedTradeIndex] ?? null);

  useEffect(() => () => runController.current?.abort(), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    setEntries([]);
    setSelectedId(null);
    setDetails(null);
    setMetrics(null);
    setTrades([]);
    setCandles([]);
    setSelectedTradeIndex(null);

    const requestContext = context;
    if (!requestContext) {
      setLoading(false);
      setError("Choose a valid start and end date.");
      return () => controller.abort();
    }

    const params = new URLSearchParams(requestContext);
    async function loadContext() {
      try {
        const response = await fetch(`/api/leaderboard?${params}`, {
          signal: controller.signal,
          cache: "no-store",
        });
        const rows = await readJson<LeaderboardEntry[]>(response);
        if (controller.signal.aborted) return;
        setEntries(rows);
        setSelectedId(rows[0]?.experiment_id ?? null);
      } catch (cause) {
        if (controller.signal.aborted) return;
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load backtest context",
        );
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void loadContext();
    return () => controller.abort();
  }, [context, attempt]);

  useEffect(() => {
    const controller = new AbortController();
    setDetails(null);
    setMetrics(null);
    setTrades([]);
    setCandles([]);
    setSelectedTradeIndex(null);
    if (!selectedId) {
      setResultLoading(false);
      return () => controller.abort();
    }
    setResultLoading(true);
    setError(null);

    async function loadResult() {
      try {
        const detailResponse = await fetch(`/api/experiments/${selectedId}`, {
          signal: controller.signal,
          cache: "no-store",
        });
        const detail = await readJson<ExperimentDetails>(detailResponse);
        const first = Date.parse(detail.inputs.dataset_start);
        const last = Date.parse(detail.inputs.dataset_end);
        const interval = TIMEFRAME_MILLISECONDS[detail.inputs.timeframe];
        const chartStart = new Date(
          Math.max(first, last - interval * (CHART_CANDLE_LIMIT - 1)),
        ).toISOString();
        const params = new URLSearchParams({
          symbol: detail.inputs.symbol,
          timeframe: detail.inputs.timeframe,
          start: chartStart,
          end: detail.inputs.dataset_end,
        });
        const [tradeResponse, candleResponse] = await Promise.all([
          fetch(`/api/experiments/${selectedId}/trades`, {
            signal: controller.signal,
            cache: "no-store",
          }),
          fetch(`/api/candles?${params}`, {
            signal: controller.signal,
            cache: "no-store",
          }),
        ]);
        const [tradeRows, candleRows] = await Promise.all([
          readJson<StoredTrade[]>(tradeResponse),
          readJson<unknown[]>(candleResponse),
        ]);
        if (controller.signal.aborted) return;
        const normalized = contextCandles(
          candleRows
            .map(normalizeCandle)
            .filter((candle): candle is Candle => candle !== null),
          detail.inputs.symbol,
          detail.inputs.timeframe,
        );
        if (normalized.length === 0)
          throw new Error(
            "No valid stored candles were returned for this experiment.",
          );
        setDetails(detail);
        setMetrics(detail.metrics);
        setTrades(tradeRows);
        setCandles(normalized);
        setSelectedTradeIndex(tradeRows.length > 0 ? 0 : null);
      } catch (cause) {
        if (controller.signal.aborted) return;
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load experiment result",
        );
      } finally {
        if (!controller.signal.aborted) setResultLoading(false);
      }
    }
    void loadResult();
    return () => controller.abort();
  }, [selectedId, attempt]);

  async function runBacktest() {
    if (!context || !selectedEntry || !details) return;
    const initialEquity = Number(capital);
    const feesBps = Number(fees);
    const slippageBps = Number(slippage);
    if (
      !Number.isFinite(initialEquity) ||
      initialEquity <= 0 ||
      !Number.isFinite(feesBps) ||
      feesBps < 0 ||
      !Number.isFinite(slippageBps) ||
      slippageBps < 0 ||
      slippageBps >= 10_000
    ) {
      setError(
        "Enter positive capital and valid non-negative fees and slippage.",
      );
      return;
    }

    runController.current?.abort();
    const controller = new AbortController();
    runController.current = controller;
    setRunning(true);
    setError(null);
    try {
      const response = await fetch("/api/experiments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol: context.symbol,
          timeframe: context.timeframe,
          start: context.start,
          end: context.end,
          strategy_definition_id: selectedEntry.strategy_definition_id,
          strategy_version: selectedEntry.strategy_version,
          initial_equity: initialEquity,
          fees_bps: feesBps,
          slippage_bps: slippageBps,
          seed: details.inputs.seed,
        }),
        signal: controller.signal,
      });
      const created = await readJson<CreatedExperiment>(response);
      if (controller.signal.aborted) return;
      setEntries((current) => [
        ...current,
        {
          ...selectedEntry,
          experiment_id: created.id,
          metrics: created.metrics,
        },
      ]);
      setMetrics(created.metrics);
      setSelectedId(created.id);
    } catch (cause) {
      if (controller.signal.aborted) return;
      setError(
        cause instanceof Error ? cause.message : "Unable to run backtest",
      );
    } finally {
      if (!controller.signal.aborted) setRunning(false);
    }
  }

  const visibleTrades = trades.slice(0, TRADE_PREVIEW_LIMIT);
  const busy = loading || resultLoading;

  return (
    <main className="content backtest-content">
      <div className="view-heading">
        <div>
          <h1>Backtest</h1>
          <p className="sr-only">
            Run one stored strategy and inspect its real result.
          </p>
        </div>
        <span className="backtest-context">
          {symbol} {timeframe}, {start} to {end}
        </span>
      </div>

      <section className="backtest-filters" aria-label="Backtest filters">
        <div className="backtest-filter-grid">
          <label>
            Symbol
            <select
              aria-label="Backtest symbol"
              value={symbol}
              onChange={(event) =>
                setSymbol(event.target.value as SupportedSymbol)
              }
            >
              {SUPPORTED_SYMBOLS.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            Timeframe
            <select
              aria-label="Backtest timeframe"
              value={timeframe}
              onChange={(event) =>
                setTimeframe(event.target.value as SupportedTimeframe)
              }
            >
              {SUPPORTED_TIMEFRAMES.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            From
            <input
              aria-label="Backtest start date"
              type="date"
              value={start}
              max={end}
              onChange={(event) => setStart(event.target.value)}
            />
          </label>
          <label>
            To
            <input
              aria-label="Backtest end date"
              type="date"
              value={end}
              min={start}
              onChange={(event) => setEnd(event.target.value)}
            />
          </label>
          <label>
            Capital
            <input
              aria-label="Backtest capital"
              type="number"
              min="0.01"
              step="any"
              value={capital}
              onChange={(event) => setCapital(event.target.value)}
            />
          </label>
          <label>
            Strategy
            <select
              aria-label="Backtest strategy"
              value={selectedId ?? ""}
              disabled={loading || entries.length === 0}
              onChange={(event) => setSelectedId(event.target.value || null)}
            >
              {entries.length === 0 && (
                <option value="">No stored strategy</option>
              )}
              {entries.map((entry) => (
                <option key={entry.experiment_id} value={entry.experiment_id}>
                  {strategyLabel(entry)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Fees (bps)
            <input
              aria-label="Backtest fees"
              type="number"
              min="0"
              step="any"
              value={fees}
              onChange={(event) => setFees(event.target.value)}
            />
          </label>
          <label>
            Slippage (bps)
            <input
              aria-label="Backtest slippage"
              type="number"
              min="0"
              max="9999"
              step="any"
              value={slippage}
              onChange={(event) => setSlippage(event.target.value)}
            />
          </label>
        </div>
        <button
          className="button backtest-run"
          type="button"
          disabled={running || busy || !context || !selectedEntry || !details}
          onClick={() => void runBacktest()}
        >
          {running ? "Running backtest…" : "Run backtest"}
        </button>
      </section>

      {error && (
        <div className="backtest-error" role="alert">
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setAttempt((value) => value + 1)}
          >
            Retry
          </button>
        </div>
      )}
      {busy && <p role="status">Loading real backtest data…</p>}
      {!busy && !error && entries.length === 0 && (
        <div className="empty backtest-empty">
          <strong>No stored experiment in this context.</strong>
          <span>
            Choose a symbol, timeframe, and date range with a completed
            experiment.
          </span>
        </div>
      )}

      {metrics && (
        <div className="backtest-metrics" aria-label="Backtest metrics">
          <div className="metric-tile">
            <span className="metric-label">Total return</span>
            <strong className="metric-value">
              {formatPercent(metrics.total_return)}
            </strong>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Net P/L</span>
            <strong className="metric-value">
              {formatMoney(metrics.net_pnl)}
            </strong>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Win rate</span>
            <strong className="metric-value">
              {formatPercent(metrics.win_rate)}
            </strong>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Max drawdown</span>
            <strong className="metric-value">
              {formatPercent(metrics.max_drawdown)}
            </strong>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Trades</span>
            <strong className="metric-value">{metrics.trade_count}</strong>
          </div>
          <div className="metric-tile">
            <span className="metric-label">Sharpe ratio</span>
            <strong className="metric-value">
              {formatNumber(metrics.sharpe_ratio)}
            </strong>
          </div>
        </div>
      )}

      {details && (
        <div className="backtest-grid">
          <section
            className="chart-card backtest-chart-panel"
            aria-label="Backtest chart"
          >
            <div className="chart-head">
              <strong>
                {details.inputs.symbol} {details.inputs.timeframe}
              </strong>
              <span className="panel-label">
                Last {candles.length} stored candles
              </span>
              <span className="spacer" />
              <span className="panel-label">Markers not mapped</span>
            </div>
            <BacktestChart
              candles={candles}
              symbol={details.inputs.symbol}
              timeframe={details.inputs.timeframe}
            />
            <footer className="chart-foot" aria-live="polite">
              {selectedTrade ? (
                <>
                  <span>
                    Entry{" "}
                    <strong>
                      {selectedTrade.entry_price.toLocaleString("en-US")}
                    </strong>
                  </span>
                  <span>
                    Exit{" "}
                    <strong>
                      {selectedTrade.exit_price.toLocaleString("en-US")}
                    </strong>
                  </span>
                  <span>{formatPercent(tradeReturn(selectedTrade))}</span>
                </>
              ) : (
                <span>Select a trade to inspect its entry and exit.</span>
              )}
            </footer>
          </section>

          <section className="backtest-trades" aria-label="Trades">
            <div className="trade-heading">
              <h2>Trades</h2>
              <span>
                {trades.length} · Profit factor{" "}
                {formatNumber(metrics?.profit_factor ?? null)}
              </span>
            </div>
            {trades.length === 0 ? (
              <p>No trades in this experiment.</p>
            ) : (
              <>
                <div
                  className="leaderboard-scroll backtest-trade-scroll"
                  role="region"
                  aria-label="Stored trade results"
                  tabIndex={0}
                >
                  <table className="leaderboard-table trade-table">
                    <thead>
                      <tr>
                        <th scope="col">Side</th>
                        <th scope="col" className="num">
                          Entry
                        </th>
                        <th scope="col" className="num">
                          Exit
                        </th>
                        <th scope="col" className="num">
                          P/L
                        </th>
                        <th scope="col" className="num">
                          Duration
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleTrades.map((trade, index) => (
                        <tr
                          key={`${trade.entry_time}-${index}`}
                          className={
                            index === selectedTradeIndex
                              ? "selected-row"
                              : undefined
                          }
                        >
                          <td>
                            <button
                              type="button"
                              className="experiment-select"
                              aria-label={`Select trade ${index + 1}`}
                              aria-pressed={index === selectedTradeIndex}
                              onClick={() => setSelectedTradeIndex(index)}
                            >
                              {trade.side}
                            </button>
                          </td>
                          <td className="num">
                            {trade.entry_price.toLocaleString("en-US")}
                          </td>
                          <td className="num">
                            {trade.exit_price.toLocaleString("en-US")}
                          </td>
                          <td className="num">{formatMoney(trade.pnl)}</td>
                          <td className="num">{tradeDuration(trade)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {trades.length > visibleTrades.length && (
                  <p className="backtest-limit">
                    Showing {visibleTrades.length} of {trades.length} stored
                    trades.
                  </p>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </main>
  );
}
