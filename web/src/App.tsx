import { useState } from "react";

import { ChartPanel } from "./components/ChartPanel";
import { Icon } from "./components/Icon";
import {
  DEFAULT_CHART_CONTEXTS,
  updateChartContext,
  type ChartContext,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "./market/chartContext";

export function App() {
  const [charts, setCharts] = useState<ChartContext[]>(() =>
    DEFAULT_CHART_CONTEXTS.map((chart) => ({ ...chart })),
  );

  function handleSymbolChange(id: number, symbol: SupportedSymbol) {
    setCharts((current) => updateChartContext(current, id, { symbol }));
  }

  function handleTimeframeChange(id: number, timeframe: SupportedTimeframe) {
    setCharts((current) => updateChartContext(current, id, { timeframe }));
  }

  return (
    <div className="app">
      <aside className="rail" aria-label="Primary navigation">
        <div className="brand" aria-hidden="true">
          <Icon name="bars" />
        </div>
        <button className="rail-item active" type="button" aria-current="page">
          <Icon name="candles" />
          <span>Realtime</span>
        </button>
        <button className="rail-item" type="button" disabled>
          <Icon name="spark" />
          <span>Discovery</span>
        </button>
        <button className="rail-item" type="button" disabled>
          <Icon name="bars" />
          <span>Backtest</span>
        </button>
        <button className="rail-item" type="button" disabled>
          <Icon name="news" />
          <span>News</span>
        </button>
        <div className="rail-spacer" />
        <button className="rail-item" type="button" disabled>
          <Icon name="settings" />
          <span>Settings</span>
        </button>
      </aside>

      <div className="shell">
        <header className="topbar">
          <div className="crumb">
            <span>Crypto Strategy Lab</span>
            <span className="sep" aria-hidden="true">
              /
            </span>
            <strong>Realtime</strong>
          </div>
          <div className="top-meta">
            <span className="status">
              <span className="dot offline" aria-hidden="true" />
              Feed offline
            </span>
            <span className="clock">{charts.length} charts</span>
          </div>
        </header>

        <nav className="tabs" aria-label="Workspace">
          <button className="tab active" type="button" aria-current="page">
            Realtime <span className="count">4</span>
          </button>
          <button className="tab" type="button" disabled>
            Discovery
          </button>
          <button className="tab" type="button" disabled>
            Backtest
          </button>
          <button className="tab" type="button" disabled>
            News
          </button>
        </nav>

        <main className="content">
          <h1 className="sr-only">Crypto Strategy Lab realtime dashboard</h1>
          <section className="workspace" aria-label="Realtime charts">
            <div className="chart-grid">
              {charts.map((chart) => (
                <ChartPanel
                  key={chart.id}
                  chart={chart}
                  onSymbolChange={handleSymbolChange}
                  onTimeframeChange={handleTimeframeChange}
                />
              ))}
            </div>

            <aside className="inspector" aria-label="Inspector">
              <div className="inspector-head">
                <span className="panel-label">Active strategy</span>
                <span className="badge warn">No data</span>
              </div>
              <div>
                <div className="strategy-name">No strategy selected</div>
                <p className="inspector-copy">
                  Strategy overlays appear when a backtest result is connected.
                </p>
              </div>
              <div className="divider" />
              <div>
                <div className="panel-label">Connection</div>
                <div className="kv">
                  <span>Source</span>
                  <strong>Binance spot</strong>
                </div>
                <div className="kv">
                  <span>Status</span>
                  <strong className="warn-text">Offline</strong>
                </div>
                <div className="kv">
                  <span>Last candle</span>
                  <strong>—</strong>
                </div>
              </div>
            </aside>
          </section>
        </main>
      </div>
    </div>
  );
}
