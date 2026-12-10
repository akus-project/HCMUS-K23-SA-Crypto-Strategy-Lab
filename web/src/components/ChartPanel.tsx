import type { ChangeEvent } from "react";

import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  isSupportedSymbol,
  type ChartContext,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "../market/chartContext";

interface ChartPanelProps {
  chart: ChartContext;
  onSymbolChange: (id: number, symbol: SupportedSymbol) => void;
  onTimeframeChange: (id: number, timeframe: SupportedTimeframe) => void;
}

export function ChartPanel({
  chart,
  onSymbolChange,
  onTimeframeChange,
}: ChartPanelProps) {
  const titleId = `chart-${chart.id}-title`;

  function handleSymbolChange(event: ChangeEvent<HTMLSelectElement>) {
    const symbol = event.target.value;
    if (isSupportedSymbol(symbol)) {
      onSymbolChange(chart.id, symbol);
    }
  }

  return (
    <article className="chart-card" aria-labelledby={titleId}>
      <h2 className="sr-only" id={titleId}>
        Chart {chart.id}: {chart.symbol} {chart.timeframe}
      </h2>
      <header className="chart-head">
        <div className="chart-id">
          <span
            className={`coin${chart.symbol === "ETHUSDT" ? " eth" : ""}`}
            aria-hidden="true"
          >
            {chart.symbol === "BTCUSDT" ? "B" : "E"}
          </span>
          <div className="pair">
            <span className="symbol-select">
              <select
                aria-label={`Chart ${chart.id} symbol`}
                value={chart.symbol}
                onChange={handleSymbolChange}
              >
                {SUPPORTED_SYMBOLS.map((symbol) => (
                  <option key={symbol} value={symbol}>
                    {symbol}
                  </option>
                ))}
              </select>
            </span>
            <small>Binance spot</small>
          </div>
        </div>
        <div
          className="tf-group"
          role="group"
          aria-label={`Chart ${chart.id} timeframe`}
        >
          {SUPPORTED_TIMEFRAMES.map((timeframe) => (
            <button
              key={timeframe}
              type="button"
              className={`tf${timeframe === chart.timeframe ? " active" : ""}`}
              aria-label={`Chart ${chart.id} timeframe ${timeframe}`}
              aria-pressed={timeframe === chart.timeframe}
              onClick={() => onTimeframeChange(chart.id, timeframe)}
            >
              {timeframe}
            </button>
          ))}
        </div>
      </header>
      <div className="chart-body">
        <div className="empty">
          <strong>No market data</strong>
          <span>
            Waiting for the {chart.symbol} {chart.timeframe} feed.
          </span>
        </div>
      </div>
      <footer className="chart-foot">
        <span>
          Feed <strong>unavailable</strong>
        </span>
        <span className="spacer" />
        <span>
          {chart.symbol} · {chart.timeframe}
        </span>
      </footer>
    </article>
  );
}
