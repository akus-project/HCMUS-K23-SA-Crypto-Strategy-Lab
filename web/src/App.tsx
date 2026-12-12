import { useCallback, useEffect, useRef, useState } from "react";

import { ChartPanel } from "./components/ChartPanel";
import { Discovery } from "./components/Discovery";
import { Icon } from "./components/Icon";
import {
  DEFAULT_CHART_CONTEXTS,
  isSupportedSymbol,
  updateChartContext,
  type ChartContext,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "./market/chartContext";
import {
  normalizeCandle,
  type Candle,
  type SelectedTrade,
} from "./market/marketData";

export function App() {
  const [activeView, setActiveView] = useState(() =>
    window.location.hash.startsWith("#discovery") ? "discovery" : "realtime",
  );
  const [charts, setCharts] = useState<ChartContext[]>(() =>
    DEFAULT_CHART_CONTEXTS.map((chart) => ({ ...chart })),
  );
  const [feedConnected, setFeedConnected] = useState(false);
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);
  const [liveCandles, setLiveCandles] = useState<Record<number, Candle | null>>(
    {},
  );
  const [lastUpdate, setLastUpdate] = useState<Candle | null>(null);
  const [selectedTrade, setSelectedTrade] = useState<SelectedTrade | null>(
    null,
  );
  const clearTrade = useCallback(() => setSelectedTrade(null), []);
  const [feedFailures, setFeedFailures] = useState<Set<string>>(
    () => new Set(),
  );
  const [staleCharts, setStaleCharts] = useState<Set<number>>(() => new Set());
  const chartsRef = useRef(charts);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const syncView = () =>
      setActiveView(
        window.location.hash.startsWith("#discovery")
          ? "discovery"
          : "realtime",
      );
    window.addEventListener("hashchange", syncView);
    return () => window.removeEventListener("hashchange", syncView);
  }, []);

  function navigateTo(view: "realtime" | "discovery") {
    setActiveView(view);
    window.history.replaceState(
      null,
      "",
      view === "discovery" ? "#discovery/leaderboard" : "#realtime",
    );
  }
  const subscribedRef = useRef<string[]>([]);
  const hasConnectedRef = useRef(false);
  const contextSignature = JSON.stringify(
    charts.map(({ symbol, timeframe }) => ({ symbol, timeframe })),
  );
  chartsRef.current = charts;

  function handleSymbolChange(id: number, symbol: SupportedSymbol) {
    setCharts((current) => updateChartContext(current, id, { symbol }));
  }

  function handleTimeframeChange(id: number, timeframe: SupportedTimeframe) {
    setCharts((current) => updateChartContext(current, id, { timeframe }));
  }

  useEffect(() => {
    let disposed = false;
    let retry: ReturnType<typeof setTimeout> | undefined;

    function connect() {
      if (disposed) {
        return;
      }
      const address = new URL("/ws", window.location.href);
      address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(address);
      socketRef.current = socket;

      socket.onopen = () => {
        if (disposed) {
          socket.close();
          return;
        }
        setFeedConnected(true);
        if (hasConnectedRef.current) {
          setHistoryRefreshKey((current) => current + 1);
          setStaleCharts(new Set(chartsRef.current.map((chart) => chart.id)));
        }
        hasConnectedRef.current = true;
        const contexts = [
          ...new Map(
            chartsRef.current.map((chart) => [
              `${chart.symbol}/${chart.timeframe}`,
              chart,
            ]),
          ).values(),
        ];
        for (const chart of contexts) {
          socket.send(
            JSON.stringify({
              action: "subscribe",
              topic: "candle",
              symbol: chart.symbol,
              timeframe: chart.timeframe,
            }),
          );
        }
        subscribedRef.current = contexts.map(
          (chart) => `${chart.symbol}/${chart.timeframe}`,
        );
      };

      socket.onmessage = (event) => {
        let message: unknown;
        try {
          message = JSON.parse(event.data);
        } catch {
          return;
        }
        if (typeof message !== "object" || message === null) {
          return;
        }
        const eventData = message as {
          type?: unknown;
          candle?: unknown;
          details?: { symbol?: unknown };
        };
        if (eventData.type === "candle" && eventData.candle !== undefined) {
          const candle = normalizeCandle(eventData.candle);
          if (candle === null) {
            return;
          }
          setLastUpdate(candle);
          setFeedFailures((current) => {
            const next = new Set(current);
            next.delete(candle.symbol);
            return next;
          });
          setStaleCharts((current) => {
            const matchingIds = chartsRef.current
              .filter(
                (chart) =>
                  chart.symbol === candle.symbol &&
                  chart.timeframe === candle.timeframe,
              )
              .map((chart) => chart.id);
            if (!matchingIds.some((id) => current.has(id))) {
              return current;
            }
            const next = new Set(current);
            matchingIds.forEach((id) => next.delete(id));
            return next;
          });
          setLiveCandles((current) => {
            const next = { ...current };
            for (const chart of chartsRef.current) {
              if (
                chart.symbol === candle.symbol &&
                chart.timeframe === candle.timeframe
              ) {
                next[chart.id] = candle;
              }
            }
            return next;
          });
        } else if (
          eventData.type === "feed_error" &&
          typeof eventData.details?.symbol === "string" &&
          isSupportedSymbol(eventData.details.symbol)
        ) {
          const symbol = eventData.details.symbol;
          setFeedFailures((current) => new Set(current).add(symbol));
        }
      };

      socket.onerror = () => socket.close();
      socket.onclose = () => {
        if (disposed) {
          return;
        }
        setFeedConnected(false);
        setFeedFailures(new Set(["BTCUSDT", "ETHUSDT"]));
        setStaleCharts(new Set(chartsRef.current.map((chart) => chart.id)));
        subscribedRef.current = [];
        retry = setTimeout(connect, 1_000);
      };
    }

    connect();
    return () => {
      disposed = true;
      if (retry !== undefined) {
        clearTimeout(retry);
      }
      socketRef.current?.close();
      socketRef.current = null;
      subscribedRef.current = [];
    };
  }, []);

  useEffect(() => {
    const socket = socketRef.current;
    if (socket === null || socket.readyState !== WebSocket.OPEN) {
      return;
    }
    const contexts = [
      ...new Map(
        charts.map((chart) => [`${chart.symbol}/${chart.timeframe}`, chart]),
      ).values(),
    ];
    const desired = contexts.map(
      (chart) => `${chart.symbol}/${chart.timeframe}`,
    );
    for (const previous of subscribedRef.current) {
      if (!desired.includes(previous)) {
        const [symbol, timeframe] = previous.split("/");
        socket.send(
          JSON.stringify({
            action: "unsubscribe",
            topic: "candle",
            symbol,
            timeframe,
          }),
        );
      }
    }
    for (const context of contexts) {
      const key = `${context.symbol}/${context.timeframe}`;
      if (!subscribedRef.current.includes(key)) {
        socket.send(
          JSON.stringify({
            action: "subscribe",
            topic: "candle",
            symbol: context.symbol,
            timeframe: context.timeframe,
          }),
        );
      }
    }
    subscribedRef.current = desired;
  }, [contextSignature, charts]);

  return (
    <div className="app">
      <aside className="rail" aria-label="Primary navigation">
        <div className="brand" aria-hidden="true">
          <Icon name="bars" />
        </div>
        <button
          className={`rail-item${activeView === "realtime" ? " active" : ""}`}
          type="button"
          aria-current={activeView === "realtime" ? "page" : undefined}
          onClick={() => navigateTo("realtime")}
        >
          <Icon name="candles" />
          <span>Realtime</span>
        </button>
        <button
          className={`rail-item${activeView === "discovery" ? " active" : ""}`}
          type="button"
          aria-current={activeView === "discovery" ? "page" : undefined}
          onClick={() => navigateTo("discovery")}
        >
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
            <strong>
              {activeView === "discovery" ? "Discovery" : "Realtime"}
            </strong>
          </div>
          <div className="top-meta">
            {activeView === "realtime" && (
              <>
                <span className="status">
                  <span
                    className={`dot${feedConnected ? " live" : " offline"}`}
                    aria-hidden="true"
                  />
                  {feedConnected ? "Feed connected" : "Feed disconnected"}
                </span>
                <span className="clock">{charts.length} charts</span>
              </>
            )}
          </div>
        </header>

        <nav className="tabs" aria-label="Workspace">
          <button
            className={`tab${activeView === "realtime" ? " active" : ""}`}
            type="button"
            aria-current={activeView === "realtime" ? "page" : undefined}
            onClick={() => navigateTo("realtime")}
          >
            Realtime <span className="count">4</span>
          </button>
          <button
            className={`tab${activeView === "discovery" ? " active" : ""}`}
            type="button"
            aria-current={activeView === "discovery" ? "page" : undefined}
            onClick={() => navigateTo("discovery")}
          >
            Discovery
          </button>
          <button className="tab" type="button" disabled>
            Backtest
          </button>
          <button className="tab" type="button" disabled>
            News
          </button>
        </nav>

        {activeView === "discovery" ? (
          <Discovery
            onClearTrade={clearTrade}
            onViewTrade={(trade) => {
              setSelectedTrade(trade);
              navigateTo("realtime");
            }}
          />
        ) : (
          <main className="content">
            <h1 className="sr-only">Crypto Strategy Lab realtime dashboard</h1>
            <section className="workspace" aria-label="Realtime charts">
              <div className="chart-grid">
                {charts.map((chart) => (
                  <ChartPanel
                    key={chart.id}
                    chart={chart}
                    connected={
                      feedConnected &&
                      !feedFailures.has(chart.symbol) &&
                      !staleCharts.has(chart.id)
                    }
                    liveCandle={liveCandles[chart.id] ?? null}
                    historyRefreshKey={historyRefreshKey}
                    selectedTrade={selectedTrade}
                    onClearTrade={clearTrade}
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
                    Strategy overlays appear when a backtest result is
                    connected.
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
                    <strong className={feedConnected ? "" : "warn-text"}>
                      {feedConnected ? "Connected" : "Disconnected"}
                    </strong>
                  </div>
                  <div className="kv">
                    <span>Last candle</span>
                    <strong>
                      {lastUpdate === null
                        ? "—"
                        : new Date(lastUpdate.open_time).toLocaleTimeString()}
                    </strong>
                  </div>
                </div>
              </aside>
            </section>
          </main>
        )}
      </div>
    </div>
  );
}
