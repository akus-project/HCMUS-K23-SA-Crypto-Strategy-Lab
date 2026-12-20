import { useEffect, useRef, useState } from "react";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";

import { readJson } from "../api";
import {
  normalizeCandle,
  type Candle,
  type StoredTrade,
} from "../market/marketData";

type StrategyDefinitionOption = {
  strategy_id: string;
  version: number;
  strategy_type: string;
  name: string;
  parameters: Record<string, unknown>;
};

type BacktestMetrics = {
  total_return: number | null;
  net_pnl: number | null;
  win_rate: number | null;
  max_drawdown: number | null;
  trade_count: number | null;
  profit_factor: number | null;
  sharpe_ratio: number | null;
};

type BacktestRunResponse = {
  id: string;
  metrics: BacktestMetrics;
  dataset_hash: string;
};

type BacktestResult = {
  id: string;
  symbol: string;
  timeframe: string;
  datasetStart: string;
  datasetEnd: string;
  datasetHash: string;
  strategyDefinitionId: string;
  strategyVersion: number;
  strategyName: string;
  parameters: Record<string, unknown>;
  initialEquity: number;
  feesBps: number;
  slippageBps: number;
  seed: number | null;
  metrics: BacktestMetrics;
};

const CANDLE_MINUTES: Record<string, number> = {
  "5m": 5,
  "15m": 15,
  "1h": 60,
  "4h": 240,
};

function yesterdayUtcDate(): string {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

function lastCandleOpen(date: string, timeframe: string): string {
  const nextMidnight = new Date(`${date}T00:00:00.000Z`);
  nextMidnight.setUTCDate(nextMidnight.getUTCDate() + 1);
  return new Date(
    nextMidnight.getTime() - (CANDLE_MINUTES[timeframe] ?? 5) * 60_000,
  ).toISOString();
}

function formatPercent(value: number | null): string {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function formatNumber(value: number | null, digits = 2): string {
  return value === null ? "—" : value.toFixed(digits);
}

function formatMoney(value: number | null): string {
  return value === null
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
      }).format(value);
}

function definitionKey(item: StrategyDefinitionOption): string {
  return `${item.strategy_id}:${item.version}`;
}

export function Backtest() {
  const [definitions, setDefinitions] = useState<StrategyDefinitionOption[]>(
    [],
  );
  const [selectedKey, setSelectedKey] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  const [symbol, setSymbol] = useState("BTCUSDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [start, setStart] = useState(yesterdayUtcDate);
  const [end, setEnd] = useState(yesterdayUtcDate);
  const [initialEquity, setInitialEquity] = useState("10000");
  const [feesBps, setFeesBps] = useState("10");
  const [slippageBps, setSlippageBps] = useState("5");
  const [seed, setSeed] = useState("42");

  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [candlesError, setCandlesError] = useState<string | null>(null);
  const [trades, setTrades] = useState<StoredTrade[]>([]);
  const [tradesLoading, setTradesLoading] = useState(false);
  const [tradesError, setTradesError] = useState<string | null>(null);
  const [selectedTradeIndex, setSelectedTradeIndex] = useState<number | null>(
    null,
  );

  const chartHostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setCatalogLoading(true);
    setCatalogError(null);
    void fetch("/api/strategy-definitions", { signal: controller.signal })
      .then((resp) =>
        readJson<{ definitions?: StrategyDefinitionOption[] }>(resp),
      )
      .then((data) => {
        if (controller.signal.aborted) return;
        const list = data.definitions ?? [];
        setDefinitions(list);
        if (list.length > 0) {
          setSelectedKey((current) =>
            current && list.some((d) => definitionKey(d) === current)
              ? current
              : definitionKey(list[0]),
          );
        }
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setCatalogError(
            cause instanceof Error
              ? cause.message
              : "Unable to load strategy definitions",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCatalogLoading(false);
      });
    return () => controller.abort();
  }, []);

  const resultId = result?.id ?? null;
  const resultSymbol = result?.symbol ?? null;
  const resultTimeframe = result?.timeframe ?? null;
  const resultStart = result?.datasetStart ?? null;
  const resultEnd = result?.datasetEnd ?? null;

  useEffect(() => {
    if (!resultId || !resultSymbol || !resultTimeframe || !resultStart || !resultEnd) {
      return;
    }
    const controller = new AbortController();
    setTradesLoading(true);
    setTradesError(null);
    setCandlesError(null);

    const candleParams = new URLSearchParams({
      symbol: resultSymbol,
      timeframe: resultTimeframe,
      start: resultStart,
      end: resultEnd,
    });

    void Promise.allSettled([
      fetch(`/api/experiments/${encodeURIComponent(resultId)}/trades`, {
        signal: controller.signal,
      }).then(readJson<StoredTrade[]>),
      fetch(`/api/candles?${candleParams}`, {
        signal: controller.signal,
      }).then(readJson<unknown[]>),
    ])
      .then(([tradesResult, candlesResult]) => {
        if (controller.signal.aborted) return;
        if (tradesResult.status === "fulfilled") {
          const rows = Array.isArray(tradesResult.value)
            ? tradesResult.value
            : [];
          setTrades(rows);
          setSelectedTradeIndex(rows.length > 0 ? 0 : null);
        } else {
          setTrades([]);
          setSelectedTradeIndex(null);
          setTradesError(
            tradesResult.reason instanceof Error
              ? tradesResult.reason.message
              : "Unable to load trades",
          );
        }
        if (candlesResult.status === "fulfilled") {
          const normalized = Array.isArray(candlesResult.value)
            ? candlesResult.value
                .map((row) => normalizeCandle(row))
                .filter((row): row is Candle => row !== null)
            : [];
          setCandles(normalized);
        } else {
          setCandles([]);
          setCandlesError(
            candlesResult.reason instanceof Error
              ? candlesResult.reason.message
              : "Unable to load chart candles",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setTradesLoading(false);
      });
    return () => controller.abort();
  }, [resultId, resultSymbol, resultTimeframe, resultStart, resultEnd]);

  useEffect(() => {
    const host = chartHostRef.current;
    if (!host) return;
    const chart = createChart(host, {
      layout: {
        background: { type: ColorType.Solid, color: "#fbfbf7" },
        textColor: "#5c666b",
      },
      grid: {
        vertLines: { color: "#eef0eb" },
        horzLines: { color: "#eef0eb" },
      },
      rightPriceScale: { borderColor: "#d2d7cf" },
      timeScale: { borderColor: "#d2d7cf", timeVisible: true },
      width: host.clientWidth || 560,
      height: 320,
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#1e7a52",
      downColor: "#b23a48",
      borderVisible: false,
      wickUpColor: "#1e7a52",
      wickDownColor: "#b23a48",
    });
    const markers = createSeriesMarkers(series, []);
    chartRef.current = chart;
    seriesRef.current = series;
    markersRef.current = markers;

    const observer =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver((entries) => {
            const width = entries[0]?.contentRect.width;
            if (width && width > 0) {
              chart.applyOptions({ width });
            }
          })
        : null;
    observer?.observe(host);

    return () => {
      observer?.disconnect();
      markers.detach();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      markersRef.current = null;
    };
  }, []);

  useEffect(() => {
    const series = seriesRef.current;
    const chart = chartRef.current;
    if (!series || !chart) return;
    series.setData(
      candles.map((c) => ({
        time: Math.floor(Date.parse(c.open_time) / 1000) as UTCTimestamp,
        open: Number(c.open),
        high: Number(c.high),
        low: Number(c.low),
        close: Number(c.close),
      })),
    );
    if (candles.length > 0) {
      chart.timeScale().fitContent();
    }
  }, [candles]);

  useEffect(() => {
    const markers = markersRef.current;
    if (!markers) return;
    const trade =
      selectedTradeIndex !== null ? trades[selectedTradeIndex] : null;
    if (!trade || candles.length === 0) {
      markers.setMarkers([]);
      return;
    }
    const candleTimes = new Set(
      candles.map((c) => Math.floor(Date.parse(c.open_time) / 1000)),
    );
    const entrySeconds = Math.floor(Date.parse(trade.entry_time) / 1000);
    const exitSeconds = Math.floor(Date.parse(trade.exit_time) / 1000);
    const nextMarkers: SeriesMarker<Time>[] = [];
    if (candleTimes.has(entrySeconds)) {
      nextMarkers.push({
        time: entrySeconds as UTCTimestamp,
        position: trade.side === "long" ? "belowBar" : "aboveBar",
        color: "#1f6b66",
        shape: trade.side === "long" ? "arrowUp" : "arrowDown",
        text: `Entry ${formatNumber(trade.entry_price)}`,
      });
    }
    if (candleTimes.has(exitSeconds)) {
      nextMarkers.push({
        time: exitSeconds as UTCTimestamp,
        position: trade.side === "long" ? "aboveBar" : "belowBar",
        color: trade.pnl >= 0 ? "#1e7a52" : "#b23a48",
        shape: "circle",
        text: `Exit ${formatNumber(trade.exit_price)}`,
      });
    }
    nextMarkers.sort((a, b) => Number(a.time) - Number(b.time));
    markers.setMarkers(nextMarkers);
  }, [candles, selectedTradeIndex, trades]);

  const selectedDefinition = definitions.find(
    (d) => definitionKey(d) === selectedKey,
  );
  const selectedTrade =
    selectedTradeIndex !== null ? (trades[selectedTradeIndex] ?? null) : null;

  async function handleRunBacktest(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedDefinition) {
      setRunError("Select a strategy definition first.");
      return;
    }
    if (!start || !end || start > end) {
      setRunError("Choose a valid start and end date.");
      return;
    }
    setRunning(true);
    setRunError(null);
    const datasetStart = new Date(`${start}T00:00:00.000Z`).toISOString();
    const datasetEnd = lastCandleOpen(end, timeframe);
    const equityNum = Number(initialEquity);
    const feesNum = Number(feesBps);
    const slippageNum = Number(slippageBps);
    const seedNum = seed.trim() ? Number(seed) : null;

    try {
      const response = await fetch("/api/experiments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol,
          timeframe,
          start: datasetStart,
          end: datasetEnd,
          strategy_definition_id: selectedDefinition.strategy_id,
          strategy_version: selectedDefinition.version,
          initial_equity: equityNum,
          fees_bps: feesNum,
          slippage_bps: slippageNum,
          seed: seedNum,
        }),
      });
      const created = await readJson<BacktestRunResponse>(response);
      setTrades([]);
      setCandles([]);
      setSelectedTradeIndex(null);
      setResult({
        id: created.id,
        symbol,
        timeframe,
        datasetStart,
        datasetEnd,
        datasetHash: created.dataset_hash,
        strategyDefinitionId: selectedDefinition.strategy_id,
        strategyVersion: selectedDefinition.version,
        strategyName: selectedDefinition.name,
        parameters: selectedDefinition.parameters,
        initialEquity: equityNum,
        feesBps: feesNum,
        slippageBps: slippageNum,
        seed: seedNum,
        metrics: created.metrics,
      });
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : "Backtest request failed",
      );
    } finally {
      setRunning(false);
    }
  }

  function applyYesterdayRange() {
    const yesterday = yesterdayUtcDate();
    setStart(yesterday);
    setEnd(yesterday);
  }

  return (
    <main className="content backtest-content">
      <div className="discovery-heading">
        <div>
          <h1>Backtest</h1>
          <p className="discovery-description">
            Run a single deterministic simulation and inspect metrics and trades.
          </p>
        </div>
        <button
          type="button"
          className="button"
          onClick={applyYesterdayRange}
        >
          Use yesterday (UTC)
        </button>
      </div>

      {catalogError && (
        <p className="discovery-error" role="alert">
          {catalogError}
        </p>
      )}

      {!catalogLoading && definitions.length === 0 && !catalogError && (
        <p className="muted-meta">
          No saved strategy definitions yet. Create one in{" "}
          <strong>Discovery → Build &amp; run</strong> first.
        </p>
      )}

      <form className="backtest-controls" onSubmit={handleRunBacktest}>
        <div className="backtest-inputs-scroll">
          <label>
            Strategy definition
            <select
              value={selectedKey}
              onChange={(e) => setSelectedKey(e.target.value)}
              disabled={definitions.length === 0}
            >
              {definitions.map((item) => (
                <option key={definitionKey(item)} value={definitionKey(item)}>
                  {item.name} ({item.strategy_type} · v{item.version})
                </option>
              ))}
            </select>
          </label>
          <label>
            Symbol
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              <option>BTCUSDT</option>
              <option>ETHUSDT</option>
            </select>
          </label>
          <label>
            Timeframe
            <select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value)}
            >
              <option>5m</option>
              <option>15m</option>
              <option>1h</option>
              <option>4h</option>
            </select>
          </label>
          <label>
            From
            <input
              type="date"
              value={start}
              max={end}
              onChange={(e) => setStart(e.target.value)}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={end}
              min={start}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <label>
            Initial equity
            <input
              type="number"
              min={1}
              value={initialEquity}
              onChange={(e) => setInitialEquity(e.target.value)}
            />
          </label>
          <label>
            Fees (bps)
            <input
              type="number"
              min={0}
              value={feesBps}
              onChange={(e) => setFeesBps(e.target.value)}
            />
          </label>
          <label>
            Slippage (bps)
            <input
              type="number"
              min={0}
              value={slippageBps}
              onChange={(e) => setSlippageBps(e.target.value)}
            />
          </label>
          <label>
            Seed
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
        </div>
        <button
          type="submit"
          className="button button-ink backtest-submit"
          disabled={running || !selectedDefinition}
        >
          {running ? "Running…" : "Run backtest"}
        </button>
      </form>

      {runError && (
        <p className="discovery-error" role="alert">
          {runError}
        </p>
      )}

      <section className="metric-tiles" aria-label="Backtest metrics">
        <div className="metric-tile">
          <span className="metric-label">Total return</span>
          <strong
            className={`metric-value ${
              result
                ? (result.metrics.total_return ?? 0) >= 0
                  ? "pos-text"
                  : "neg-text"
                : ""
            }`}
          >
            {formatPercent(result?.metrics.total_return ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Net P/L</span>
          <strong
            className={`metric-value ${
              result
                ? (result.metrics.net_pnl ?? 0) >= 0
                  ? "pos-text"
                  : "neg-text"
                : ""
            }`}
          >
            {formatMoney(result?.metrics.net_pnl ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Win rate</span>
          <strong className="metric-value">
            {formatPercent(result?.metrics.win_rate ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Max drawdown</span>
          <strong className="metric-value">
            {formatPercent(result?.metrics.max_drawdown ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Trades</span>
          <strong className="metric-value">
            {result?.metrics.trade_count ?? "—"}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Sharpe ratio</span>
          <strong className="metric-value">
            {formatNumber(result?.metrics.sharpe_ratio ?? null)}
          </strong>
        </div>
      </section>

      <div className="backtest-split">
        <section
          className="experiment-details backtest-summary-pane"
          aria-label="Backtest chart and provenance"
        >
          <div className="details-heading">
            <h2>
              {result
                ? `${result.symbol} ${result.timeframe} · ${result.strategyName} (v${result.strategyVersion})`
                : `${symbol} ${timeframe} · Ready to simulate`}
            </h2>
            {result && (
              <span className="muted-meta mono">
                {candles.length} candles
              </span>
            )}
          </div>
          {candlesError && (
            <p className="discovery-error" role="alert">
              {candlesError}
            </p>
          )}
          <div
            ref={chartHostRef}
            className="backtest-chart-host"
            aria-label="Backtest price chart"
          />
          {selectedTrade && (
            <div className="backtest-chart-footer mono">
              <span>
                {selectedTrade.side.toUpperCase()} · Entry{" "}
                {formatNumber(selectedTrade.entry_price)} · Exit{" "}
                {formatNumber(selectedTrade.exit_price)} ·{" "}
                {formatMoney(selectedTrade.pnl)}
              </span>
              {result && (
                <span>
                  Fees {result.feesBps} bps · Slippage {result.slippageBps} bps
                </span>
              )}
            </div>
          )}
          {result && (
            <dl className="evidence-list">
              <div>
                <dt>Experiment ID</dt>
                <dd className="mono">{result.id}</dd>
              </div>
              <div>
                <dt>Dataset hash</dt>
                <dd className="mono">{result.datasetHash}</dd>
              </div>
              <div>
                <dt>Parameters</dt>
                <dd className="mono">{JSON.stringify(result.parameters)}</dd>
              </div>
            </dl>
          )}
        </section>

        <section
          className="experiment-details backtest-trades-pane"
          aria-label="Backtest trades"
        >
          <div className="details-heading">
            <h2>
              Trades <span className="muted-meta">{trades.length} trades</span>
            </h2>
            <span className="muted-meta mono">
              Profit factor {formatNumber(result?.metrics.profit_factor ?? null)}
            </span>
          </div>

          {tradesLoading && <p className="muted-meta">Loading trades…</p>}
          {tradesError && (
            <p className="discovery-error" role="alert">
              {tradesError}
            </p>
          )}
          {!tradesLoading && !tradesError && (
            <div className="leaderboard-scroll">
              <table className="leaderboard-table">
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col">Side</th>
                    <th scope="col">Entry</th>
                    <th scope="col">Exit</th>
                    <th scope="col">P/L</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="empty-cell">
                        {result
                          ? "No closed trades in this simulation window."
                          : "Run a backtest to inspect simulated trades."}
                      </td>
                    </tr>
                  ) : (
                    trades.map((trade, index) => (
                      <tr
                        key={`${trade.entry_time}-${index}`}
                        className={
                          index === selectedTradeIndex ? "selected-row" : ""
                        }
                        onClick={() => setSelectedTradeIndex(index)}
                      >
                        <td>
                          <button
                            type="button"
                            className="experiment-select"
                            aria-pressed={index === selectedTradeIndex}
                            aria-label={`Select trade ${index + 1}`}
                            onClick={() => setSelectedTradeIndex(index)}
                          >
                            {index + 1}
                          </button>
                        </td>
                        <td>{trade.side}</td>
                        <td>
                          {new Date(trade.entry_time).toLocaleString("en-US", {
                            timeZone: "UTC",
                          })}{" "}
                          UTC · {formatNumber(trade.entry_price)}
                        </td>
                        <td>
                          {new Date(trade.exit_time).toLocaleString("en-US", {
                            timeZone: "UTC",
                          })}{" "}
                          UTC · {formatNumber(trade.exit_price)}
                        </td>
                        <td
                          className={
                            trade.pnl >= 0 ? "pos-text" : "neg-text"
                          }
                        >
                          {formatMoney(trade.pnl)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
