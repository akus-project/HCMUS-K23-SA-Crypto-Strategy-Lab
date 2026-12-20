import { useCallback, useEffect, useRef, useState } from "react";

import { Backtest } from "./components/Backtest";
import { ChartPanel } from "./components/ChartPanel";
import { Discovery } from "./components/Discovery";
import { Icon } from "./components/Icon";
import { News } from "./components/News";
import { Badge } from "./components/ui/badge";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { Separator } from "./components/ui/separator";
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
  TIMEFRAME_MILLISECONDS,
  type Candle,
  type SelectedTrade,
  type StoredTrade,
} from "./market/marketData";
import {
  parseTraceStatus,
  traceRequestUrl,
  type TraceChartSelection,
  type TraceChartSnapshot,
  type TraceIdentity,
} from "./market/traceData";

interface ActiveTrace extends TraceChartSelection {
  chartId: number;
}

interface ActiveTraceSnapshot {
  chartId: number;
  snapshot: TraceChartSnapshot;
}

async function readTraceJson(response: Response): Promise<unknown> {
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (response.ok) return body;
  if (
    typeof body === "object" &&
    body !== null &&
    "detail" in body &&
    typeof body.detail === "object" &&
    body.detail !== null &&
    "code" in body.detail &&
    typeof body.detail.code === "string"
  ) {
    throw new Error(body.detail.code);
  }
  if (
    typeof body === "object" &&
    body !== null &&
    "detail" in body &&
    typeof body.detail === "string"
  ) {
    throw new Error(body.detail);
  }
  throw new Error(`Trace service returned HTTP ${response.status}.`);
}

function formatTraceTime(value: string): string {
  return `${new Date(value).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

function traceCandleCount(identity: TraceIdentity): number {
  return (
    (Date.parse(identity.dataset_end) - Date.parse(identity.dataset_start)) /
      TIMEFRAME_MILLISECONDS[identity.timeframe] +
    1
  );
}

type Workspace = "realtime" | "discovery" | "backtest" | "news";

function workspaceFromHash(): Workspace {
  if (window.location.hash.startsWith("#news")) return "news";
  if (window.location.hash.startsWith("#backtest")) return "backtest";
  return window.location.hash.startsWith("#discovery")
    ? "discovery"
    : "realtime";
}

export function App() {
  const [activeView, setActiveView] = useState(workspaceFromHash);
  const [charts, setCharts] = useState<ChartContext[]>(() =>
    DEFAULT_CHART_CONTEXTS.map((chart) => ({ ...chart })),
  );
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [commandFilter, setCommandFilter] = useState("");
  const commandDialog = useRef<HTMLDialogElement>(null);
  const commandInput = useRef<HTMLInputElement>(null);
  const commandTrigger = useRef<HTMLButtonElement>(null);
  const detailsDialog = useRef<HTMLDialogElement>(null);
  const detailsTrigger = useRef<HTMLButtonElement>(null);
  const contextTrigger = useRef<HTMLButtonElement>(null);
  const contextClose = useRef<HTMLButtonElement>(null);
  const openCommand = useCallback(() => {
    setCommandFilter("");
    if (!commandDialog.current?.open) commandDialog.current?.showModal();
    commandInput.current?.focus();
  }, []);

  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openCommand();
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [openCommand]);

  useEffect(() => {
    if (inspectorOpen && activeView === "realtime")
      contextClose.current?.focus();
  }, [inspectorOpen, activeView]);

  function closeContext() {
    setInspectorOpen(false);
    contextTrigger.current?.focus();
  }

  function closeCommand() {
    commandDialog.current?.close();
    commandTrigger.current?.focus();
  }

  function closeDetails() {
    detailsDialog.current?.close();
    detailsTrigger.current?.focus();
  }
  const [feedConnected, setFeedConnected] = useState(false);
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);
  const [liveCandles, setLiveCandles] = useState<Record<number, Candle | null>>(
    {},
  );
  const [lastUpdate, setLastUpdate] = useState<Candle | null>(null);
  const [selectedTrade, setSelectedTrade] = useState<SelectedTrade | null>(
    null,
  );
  const [activeTrace, setActiveTrace] = useState<ActiveTrace | null>(null);
  const [traceSnapshot, setTraceSnapshot] =
    useState<ActiveTraceSnapshot | null>(null);
  const clearTrade = useCallback(() => setSelectedTrade(null), []);
  const activeTraceRef = useRef(activeTrace);
  activeTraceRef.current = activeTrace;
  const traceRequestControllerRef = useRef<AbortController | null>(null);
  const clearTrace = useCallback((nextExperimentId?: string | null) => {
    if (
      nextExperimentId &&
      activeTraceRef.current?.identity.id === nextExperimentId
    )
      return;
    traceRequestControllerRef.current?.abort();
    traceRequestControllerRef.current = null;
    setTraceSnapshot(null);
    setActiveTrace(null);
  }, []);
  const handleTraceSnapshotChange = useCallback(
    (chartId: number, snapshot: TraceChartSnapshot) => {
      const current = activeTraceRef.current;
      if (
        current?.chartId === chartId &&
        current.identity.id === snapshot.experimentId
      ) {
        setTraceSnapshot({ chartId, snapshot });
      }
    },
    [],
  );
  const [feedFailures, setFeedFailures] = useState<Set<string>>(
    () => new Set(),
  );
  const [staleCharts, setStaleCharts] = useState<Set<number>>(() => new Set());
  const chartsRef = useRef(charts);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const syncView = () => setActiveView(workspaceFromHash());
    window.addEventListener("hashchange", syncView);
    window.addEventListener("popstate", syncView);
    return () => {
      window.removeEventListener("hashchange", syncView);
      window.removeEventListener("popstate", syncView);
    };
  }, []);

  useEffect(
    () => () => {
      traceRequestControllerRef.current?.abort();
    },
    [],
  );

  function navigateTo(view: Workspace) {
    setActiveView(view);
    const targetHash =
      view === "discovery" ? "#discovery/leaderboard" : `#${view}`;
    if (window.location.hash !== targetHash) {
      window.history.pushState(null, "", targetHash);
    }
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

  function handleViewTrace(
    identity: TraceIdentity,
    trades: readonly StoredTrade[],
  ) {
    traceRequestControllerRef.current?.abort();
    traceRequestControllerRef.current = null;
    const matchingChart = charts.find(
      (chart) =>
        chart.symbol === identity.symbol &&
        chart.timeframe === identity.timeframe,
    );
    const targetChart = matchingChart ?? charts[0];
    if (!targetChart) return;
    clearTrade();
    setTraceSnapshot(null);
    navigateTo("realtime");
    setInspectorOpen(true);
    if (!matchingChart) {
      setActiveTrace({
        chartId: targetChart.id,
        identity,
        trades,
        launchState: "context_mismatch",
      });
      return;
    }

    const controller = new AbortController();
    traceRequestControllerRef.current = controller;
    setActiveTrace({
      chartId: matchingChart.id,
      identity,
      trades,
      launchState: "submitting",
    });
    void fetch(traceRequestUrl(identity.id), {
      method: "POST",
      signal: controller.signal,
    })
      .then(readTraceJson)
      .then((body) => parseTraceStatus(body, identity))
      .then((status) => {
        if (controller.signal.aborted) return;
        setActiveTrace((current) =>
          current?.identity.id === identity.id &&
          current.chartId === matchingChart.id
            ? { ...current, launchState: "accepted", status }
            : current,
        );
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setActiveTrace((current) =>
          current?.identity.id === identity.id &&
          current.chartId === matchingChart.id
            ? {
                ...current,
                launchState: "error",
                error:
                  cause instanceof Error
                    ? cause.message
                    : "Trace request failed.",
              }
            : current,
        );
      });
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

  const selectedTraceSnapshot =
    activeTrace !== null &&
    traceSnapshot?.chartId === activeTrace.chartId &&
    traceSnapshot.snapshot.experimentId === activeTrace.identity.id
      ? traceSnapshot.snapshot
      : null;
  const selectedTraceStatus =
    selectedTraceSnapshot?.status ?? activeTrace?.status ?? null;
  const selectedTracePhase =
    selectedTraceSnapshot?.phase ??
    (activeTrace === null
      ? null
      : activeTrace.launchState === "context_mismatch"
        ? "context_mismatch"
        : activeTrace.launchState === "submitting"
          ? "submitting"
          : activeTrace.launchState === "error"
            ? "error"
            : "checking");
  const selectedTraceStateText =
    selectedTracePhase === "context_mismatch"
      ? "Context does not match. Signals, levels, and trades are not shown on this chart."
      : selectedTracePhase === "submitting" ||
          selectedTracePhase === "checking" ||
          selectedTracePhase === "pending" ||
          selectedTracePhase === "loading_pages"
        ? "Building historical trace…"
        : selectedTracePhase === "unavailable" &&
            selectedTraceStatus?.status === "unavailable"
          ? `Trace unavailable · ${selectedTraceStatus.reason}`
          : selectedTracePhase === "failed" &&
              selectedTraceStatus?.status === "failed"
            ? `Trace build failed · ${selectedTraceStatus.error}`
            : selectedTracePhase === "error"
              ? `Trace request failed · ${activeTrace?.error ?? "service unavailable"}`
              : selectedTraceSnapshot?.pageError
                ? `Historical page unavailable · ${selectedTraceSnapshot.pageError}`
                : null;

  return (
    <div className="app">
      <div className="shell">
        <header className="command-bar">
          <div className="brand">
            <Icon name="bars" />
            <span>Crypto Strategy Lab</span>
          </div>
          <nav className="mode-tabs" aria-label="Workspace">
            <button
              className={`mode${activeView === "realtime" ? " active" : ""}`}
              type="button"
              aria-current={activeView === "realtime" ? "page" : undefined}
              onClick={() => navigateTo("realtime")}
            >
              <Icon name="candles" /> Realtime <span className="count">4</span>
            </button>
            <button
              className={`mode${activeView === "discovery" ? " active" : ""}`}
              type="button"
              aria-current={activeView === "discovery" ? "page" : undefined}
              onClick={() => navigateTo("discovery")}
            >
              <Icon name="spark" /> Discovery
            </button>
            <button
              className={`mode${activeView === "backtest" ? " active" : ""}`}
              type="button"
              aria-current={activeView === "backtest" ? "page" : undefined}
              onClick={() => navigateTo("backtest")}
            >
              <Icon name="bars" /> Backtest
            </button>
            <button
              className={`mode${activeView === "news" ? " active" : ""}`}
              type="button"
              aria-current={activeView === "news" ? "page" : undefined}
              onClick={() => navigateTo("news")}
            >
              <Icon name="news" /> News
            </button>
          </nav>
          <button
            className="command-search"
            type="button"
            ref={commandTrigger}
            aria-haspopup="dialog"
            onClick={openCommand}
          >
            Go to workspace <kbd aria-hidden="true">Ctrl / ⌘ K</kbd>
          </button>
          <Badge variant={feedConnected ? "positive" : "warning"}>
            {feedConnected ? "Feed connected" : "Feed disconnected"}
          </Badge>
        </header>
        <div className="context-bar" aria-label="Active research context">
          <strong>
            {activeView === "realtime"
              ? "Realtime"
              : activeView === "news"
                ? "News"
                : activeView === "backtest"
                  ? "Backtest"
                  : "Discovery"}
          </strong>
          <span>
            {activeView === "realtime"
              ? "Four independent market contexts"
              : activeView === "news"
                ? "BTCUSDT · recent 1h sentiment"
                : activeView === "backtest"
                  ? "Single-strategy simulation · metrics and trades"
                  : "Completed experiments · context filters below"}
          </span>
          <Button
            type="button"
            variant="default"
            size="sm"
            ref={detailsTrigger}
            hidden={activeView === "news" || activeView === "backtest"}
            aria-haspopup="dialog"
            onClick={() => detailsDialog.current?.showModal()}
          >
            Details
          </Button>
        </div>

        {activeView === "news" ? (
          <News />
        ) : activeView === "backtest" ? (
          <Backtest />
        ) : activeView === "discovery" ? (
          <Discovery
            onClearTrade={clearTrade}
            onClearTrace={clearTrace}
            onViewTrace={handleViewTrace}
            onViewTrade={(trade) => {
              clearTrace(trade.experimentId);
              setSelectedTrade(trade);
              navigateTo("realtime");
            }}
          />
        ) : (
          <main className="content">
            <h1 className="sr-only">Crypto Strategy Lab realtime dashboard</h1>
            <section
              className={`workspace${inspectorOpen ? " with-inspector" : ""}`}
              aria-label="Realtime charts"
            >
              <div className="view-heading">
                <h2>Realtime</h2>
                <Button
                  type="button"
                  variant="default"
                  size="sm"
                  ref={contextTrigger}
                  aria-expanded={inspectorOpen}
                  aria-controls="context-drawer"
                  onClick={() => setInspectorOpen(!inspectorOpen)}
                >
                  Context
                </Button>
              </div>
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
                    selectedTrace={
                      activeTrace?.chartId === chart.id ? activeTrace : null
                    }
                    onClearTrade={clearTrade}
                    onClearTrace={clearTrace}
                    onTraceSnapshotChange={handleTraceSnapshotChange}
                    onSymbolChange={handleSymbolChange}
                    onTimeframeChange={handleTimeframeChange}
                  />
                ))}
              </div>

              <aside
                hidden={!inspectorOpen}
                id="context-drawer"
                className="inspector"
                aria-label="Inspector"
                onKeyDown={(event) => {
                  if (event.key === "Escape") closeContext();
                }}
              >
                <button
                  className="text-button context-close"
                  type="button"
                  ref={contextClose}
                  onClick={closeContext}
                >
                  Close context
                </button>
                {activeTrace ? (
                  <>
                    <div className="inspector-head">
                      <span className="panel-label">Selected experiment</span>
                      <button
                        className="text-button trace-inspector-clear"
                        type="button"
                        onClick={() => clearTrace()}
                      >
                        Clear trace
                      </button>
                    </div>
                    <div>
                      <div className="strategy-name">Historical trace</div>
                      <p className="inspector-copy">
                        Experiment {activeTrace.identity.id} ·{" "}
                        {activeTrace.identity.symbol}{" "}
                        {activeTrace.identity.timeframe}
                      </p>
                    </div>
                    {selectedTraceStateText && (
                      <p
                        className="trace-inspector-state"
                        role={
                          selectedTracePhase === "failed" ||
                          selectedTracePhase === "unavailable" ||
                          selectedTracePhase === "error"
                            ? "alert"
                            : "status"
                        }
                      >
                        {selectedTraceStateText}
                      </p>
                    )}
                    <div className="divider" />
                    <div className="trace-inspector-section">
                      <span className="panel-label">Result identity</span>
                      <div className="kv trace-kv">
                        <span>Chart context</span>
                        <strong>
                          {activeTrace.identity.symbol} ·{" "}
                          {activeTrace.identity.timeframe}
                        </strong>
                      </div>
                      <div className="kv trace-kv">
                        <span>Dataset window</span>
                        <strong>
                          {formatTraceTime(activeTrace.identity.dataset_start)}{" "}
                          — {formatTraceTime(activeTrace.identity.dataset_end)}
                        </strong>
                      </div>
                      <div className="kv trace-kv">
                        <span>Dataset hash</span>
                        <strong>{activeTrace.identity.dataset_hash}</strong>
                      </div>
                      <div className="kv trace-kv">
                        <span>Strategy</span>
                        <strong>
                          {activeTrace.identity.strategy_definition_id} · v
                          {activeTrace.identity.strategy_version}
                        </strong>
                      </div>
                      <div className="kv trace-kv">
                        <span>Parameters</span>
                        <strong>
                          {JSON.stringify(activeTrace.identity.parameters)}
                        </strong>
                      </div>
                      <div className="kv trace-kv">
                        <span>Engine / revision</span>
                        <strong>
                          {activeTrace.identity.engine_version} ·{" "}
                          {activeTrace.identity.code_revision}
                        </strong>
                      </div>
                    </div>
                    <div className="divider" />
                    <div className="trace-inspector-section">
                      <span className="panel-label">
                        Verified loaded window
                      </span>
                      <div className="kv trace-kv">
                        <span>Loaded candles</span>
                        <strong>
                          {selectedTraceSnapshot?.loadedCandleCount ?? 0} of{" "}
                          {selectedTraceStatus?.status === "available"
                            ? traceCandleCount(activeTrace.identity)
                            : "—"}
                        </strong>
                      </div>
                      {selectedTraceSnapshot?.loadedCandleStart &&
                        selectedTraceSnapshot.loadedCandleEnd && (
                          <div className="kv trace-kv">
                            <span>Loaded bounds</span>
                            <strong>
                              {formatTraceTime(
                                selectedTraceSnapshot.loadedCandleStart,
                              )}{" "}
                              —{" "}
                              {formatTraceTime(
                                selectedTraceSnapshot.loadedCandleEnd,
                              )}
                            </strong>
                          </div>
                        )}
                      <div className="kv trace-kv">
                        <span>Complete bounds</span>
                        <strong>
                          {formatTraceTime(activeTrace.identity.dataset_start)}{" "}
                          — {formatTraceTime(activeTrace.identity.dataset_end)}
                        </strong>
                      </div>
                      {selectedTraceStatus?.status === "available" && (
                        <div className="kv trace-kv">
                          <span>Complete trace</span>
                          <strong>
                            {selectedTraceStatus.point_count.toLocaleString()}{" "}
                            points · {selectedTraceStatus.page_count} pages
                          </strong>
                        </div>
                      )}
                      {selectedTraceSnapshot?.latestPoint && (
                        <>
                          <div className="kv trace-kv">
                            <span>Latest signal</span>
                            <strong>
                              {selectedTraceSnapshot.latestPoint.signal} ·{" "}
                              {selectedTraceSnapshot.latestPoint.position ??
                                "flat"}
                            </strong>
                          </div>
                          <div className="kv trace-kv">
                            <span>Evaluated candle</span>
                            <strong>
                              {formatTraceTime(
                                selectedTraceSnapshot.latestPoint
                                  .candle_open_time,
                              )}
                            </strong>
                          </div>
                          <div className="kv trace-kv">
                            <span>Signal close</span>
                            <strong>
                              {formatTraceTime(
                                selectedTraceSnapshot.latestPoint
                                  .signal_close_time,
                              )}
                            </strong>
                          </div>
                          <div className="kv trace-kv">
                            <span>Next candle open</span>
                            <strong>
                              {formatTraceTime(
                                selectedTraceSnapshot.latestPoint
                                  .next_open_time,
                              )}
                            </strong>
                          </div>
                          <div className="trace-indicators">
                            <span className="panel-label">
                              Engine indicators
                            </span>
                            {Object.entries(
                              selectedTraceSnapshot.latestPoint.indicators,
                            ).length === 0 ? (
                              <p className="inspector-copy">
                                No indicators recorded for this candle.
                              </p>
                            ) : (
                              Object.entries(
                                selectedTraceSnapshot.latestPoint.indicators,
                              ).map(([name, value]) => (
                                <div className="kv trace-kv" key={name}>
                                  <span>{name}</span>
                                  <strong>{value}</strong>
                                </div>
                              ))
                            )}
                          </div>
                        </>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <div className="inspector-head">
                      <span className="panel-label">Active strategy</span>
                      <Badge variant="warning">No data</Badge>
                    </div>
                    <div>
                      <div className="strategy-name">No strategy selected</div>
                      <p className="inspector-copy">
                        Strategy overlays appear when a backtest result is
                        connected.
                      </p>
                    </div>
                  </>
                )}
                <Separator className="my-2" />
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
      <dialog
        ref={commandDialog}
        className="workspace-dialog"
        aria-labelledby="command-title"
        onCancel={(event) => {
          event.preventDefault();
          closeCommand();
        }}
      >
        <div className="dialog-heading">
          <h2 id="command-title">Go to workspace</h2>
          <Button type="button" size="sm" onClick={closeCommand}>
            Close commands
          </Button>
        </div>
        <Input
          type="search"
          aria-label="Find workspace"
          ref={commandInput}
          value={commandFilter}
          onChange={(event) => setCommandFilter(event.target.value)}
        />
        {(["Realtime", "Discovery", "Backtest", "News"] as const)
          .filter((view) =>
            view.toLowerCase().includes(commandFilter.toLowerCase()),
          )
          .map((view) => (
            <button
              className="command-destination"
              type="button"
              key={view}
              onClick={() => {
                closeCommand();
                navigateTo(
                  view === "Realtime"
                    ? "realtime"
                    : view === "News"
                      ? "news"
                      : view === "Backtest"
                        ? "backtest"
                        : "discovery",
                );
              }}
            >
              {view}
            </button>
          ))}
        {!["realtime", "discovery", "backtest", "news"].some((view) =>
          view.includes(commandFilter.toLowerCase()),
        ) && <p role="status">No matching workspace.</p>}
      </dialog>
      <dialog
        ref={detailsDialog}
        className="workspace-dialog"
        aria-labelledby="context-title"
        onCancel={(event) => {
          event.preventDefault();
          closeDetails();
        }}
      >
        <div className="dialog-heading">
          <h2 id="context-title">Research context</h2>
          <Button type="button" size="sm" onClick={closeDetails}>
            Close details
          </Button>
        </div>
        {activeView === "realtime" ? (
          <>
            <p>Charts keep independent symbol and timeframe selections.</p>
            <ul>
              {charts.map((chart) => (
                <li key={chart.id}>
                  Chart {chart.id} · {chart.symbol} · {chart.timeframe}
                </li>
              ))}
            </ul>
            <p>
              Source: Binance spot.{" "}
              {feedConnected ? "Feed connected" : "Feed disconnected"}. Chart
              labels report stale or unavailable data.
            </p>
          </>
        ) : (
          <p>
            The leaderboard context filters define its symbol, timeframe, and
            dataset window. Select a result to inspect its recorded inputs,
            metrics, trades, and historical trace.
          </p>
        )}
      </dialog>
    </div>
  );
}
