import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type HistogramData,
  type IChartApi,
  type ITimeScaleApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";

import {
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  isSupportedSymbol,
  type ChartContext,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "../market/chartContext";
import {
  historyUrl,
  HISTORY_CANDLE_COUNT,
  contextCandles,
  mergeCandles,
  normalizeCandle,
  TIMEFRAME_MILLISECONDS,
  type Candle,
  type SelectedTrade,
  type StoredTrade,
} from "../market/marketData";
import { Select } from "./ui/select";
import { useDocumentTheme } from "../lib/theme";
import {
  adjacentTracePageIndex,
  initialTracePageIndexes,
  mergeTracePages,
  parseTracePage,
  parseTraceStatus,
  tracePageUrl,
  traceStatusUrl,
  type TraceAvailableStatus,
  type TraceChartSelection,
  type TraceChartSnapshot,
  type TracePage,
  type TracePoint,
  type TraceStatus,
  type TraceViewPhase,
} from "../market/traceData";

interface ChartPanelProps {
  chart: ChartContext;
  connected: boolean;
  liveCandle: Candle | null;
  historyRefreshKey: number;
  selectedTrade?: SelectedTrade | null;
  selectedTrace?: TraceChartSelection | null;
  onClearTrade?: () => void;
  onClearTrace?: () => void;
  onTraceSnapshotChange?: (
    chartId: number,
    snapshot: TraceChartSnapshot,
  ) => void;
  onSymbolChange: (id: number, symbol: SupportedSymbol) => void;
  onTimeframeChange: (id: number, timeframe: SupportedTimeframe) => void;
}

interface MarketState {
  candles: Candle[];
  loading: boolean;
  error: string | null;
}

interface TraceViewState {
  experimentId: string | null;
  phase: TraceViewPhase | null;
  status: TraceStatus | null;
  pages: TracePage[];
  pageLoading: number | null;
  pageError: string | null;
  pageErrorIndex: number | null;
  error: string | null;
}

function emptyTraceView(): TraceViewState {
  return {
    experimentId: null,
    phase: null,
    status: null,
    pages: [],
    pageLoading: null,
    pageError: null,
    pageErrorIndex: null,
    error: null,
  };
}

function numeric(value: number | string): number {
  return Number(value);
}

function timestamp(candle: Candle): UTCTimestamp {
  return Math.floor(Date.parse(candle.open_time) / 1000) as UTCTimestamp;
}

function candleData(candle: Candle) {
  return {
    time: timestamp(candle),
    open: numeric(candle.open),
    high: numeric(candle.high),
    low: numeric(candle.low),
    close: numeric(candle.close),
  };
}

function volumeData(candle: Candle): HistogramData<Time> | null {
  if (candle.volume === null) {
    return null;
  }
  return {
    time: timestamp(candle),
    value: numeric(candle.volume),
    color:
      numeric(candle.close) >= numeric(candle.open)
        ? "rgba(30, 122, 82, 0.38)"
        : "rgba(178, 58, 72, 0.38)",
  };
}

function executionMarkers(
  trade: StoredTrade,
  byOpenTime: ReadonlyMap<number, Candle>,
  timeframe: SupportedTimeframe,
  selected = true,
): SeriesMarker<Time>[] {
  const color = selected ? "#1F6B66" : "#5C666B";
  const markers: SeriesMarker<Time>[] = [];
  const entry = byOpenTime.get(Date.parse(trade.entry_time));
  const exitTime = Date.parse(trade.exit_time);
  const exit = byOpenTime.get(
    trade.exit_reason === "end_of_data"
      ? exitTime - TIMEFRAME_MILLISECONDS[timeframe]
      : exitTime,
  );
  if (entry)
    markers.push({
      time: timestamp(entry),
      id: `entry:${trade.entry_time}`,
      position: "belowBar",
      color,
      shape: selected ? "arrowUp" : "circle",
      text: selected
        ? `Entry · ${new Date(trade.entry_time).toISOString().slice(11, 16)} UTC · ${numeric(trade.entry_price).toLocaleString("en-US")}`
        : "",
    });
  if (exit)
    markers.push({
      time: timestamp(exit),
      id: `exit:${trade.exit_time}`,
      position: "aboveBar",
      color,
      shape: selected ? "arrowDown" : "circle",
      text: selected
        ? `Exit · ${new Date(trade.exit_time).toISOString().slice(11, 16)} UTC · ${numeric(trade.exit_price).toLocaleString("en-US")}`
        : "",
    });
  return markers.sort((left, right) => Number(left.time) - Number(right.time));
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
    typeof body.detail === "string"
  ) {
    throw new Error(body.detail);
  }
  throw new Error(`Trace service returned HTTP ${response.status}.`);
}

function formatTraceTime(value: string): string {
  return `${new Date(value).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

function waitForTrace(signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new Error("Trace request aborted."));
      return;
    }
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", abort);
      resolve();
    }, 1_000);
    function abort() {
      clearTimeout(timer);
      reject(new Error("Trace request aborted."));
    }
    signal.addEventListener("abort", abort, { once: true });
  });
}

async function fetchTracePage(
  selection: TraceChartSelection,
  manifest: TraceAvailableStatus,
  pageIndex: number,
  signal: AbortSignal,
): Promise<TracePage> {
  const response = await fetch(tracePageUrl(selection.identity.id, pageIndex), {
    signal,
  });
  const body = await readTraceJson(response);
  return parseTracePage(body, selection.identity, manifest, pageIndex);
}

export function ChartPanel({
  chart,
  connected,
  liveCandle,
  historyRefreshKey,
  selectedTrade = null,
  selectedTrace = null,
  onClearTrade,
  onClearTrace,
  onTraceSnapshotChange,
  onSymbolChange,
  onTimeframeChange,
}: ChartPanelProps) {
  const theme = useDocumentTheme();
  const titleId = `chart-${chart.id}-title`;
  const [historyExpanded, setHistoryExpanded] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const traceCandleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const traceVolumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const traceMarkersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const timeScaleRef = useRef<ITimeScaleApi<Time> | null>(null);
  const traceControllerRef = useRef<AbortController | null>(null);
  const traceViewportExperimentRef = useRef<string | null>(null);
  const renderedCandlesRef = useRef<Candle[]>([]);
  const [market, setMarket] = useState<MarketState>({
    candles: [],
    loading: true,
    error: null,
  });
  const [liveCandles, setLiveCandles] = useState<Candle[]>([]);
  const [traceView, setTraceView] = useState<TraceViewState>(emptyTraceView);
  const contextMarketCandles = useMemo(
    () => contextCandles(market.candles, chart.symbol, chart.timeframe),
    [chart.symbol, chart.timeframe, market.candles],
  );
  const candles = useMemo(
    () =>
      contextCandles(liveCandles, chart.symbol, chart.timeframe)
        .reduce(mergeCandles, contextMarketCandles)
        .slice(-HISTORY_CANDLE_COUNT),
    [chart.symbol, chart.timeframe, contextMarketCandles, liveCandles],
  );
  const traceContextMatches =
    selectedTrace?.identity.symbol === chart.symbol &&
    selectedTrace.identity.timeframe === chart.timeframe;
  const currentTraceView =
    selectedTrace && traceView.experimentId === selectedTrace.identity.id
      ? traceView
      : null;
  const tracePages = currentTraceView?.pages ?? [];
  const traceStatus = currentTraceView?.status ?? selectedTrace?.status ?? null;
  const tracePhase: TraceViewPhase | null =
    selectedTrace === null
      ? null
      : !traceContextMatches || selectedTrace.launchState === "context_mismatch"
        ? "context_mismatch"
        : selectedTrace.launchState === "submitting"
          ? "submitting"
          : selectedTrace.launchState === "error"
            ? "error"
            : (currentTraceView?.phase ?? "checking");
  const traceOwnsChart = selectedTrace !== null && traceContextMatches;
  const traceCandles = useMemo(
    () =>
      traceContextMatches && currentTraceView?.phase === "available"
        ? mergeTracePages(tracePages)
        : [],
    [currentTraceView?.phase, traceContextMatches, tracePages],
  );
  const tracePoints = useMemo(
    () =>
      traceContextMatches && currentTraceView?.phase === "available"
        ? tracePages.flatMap((page) => page.points)
        : [],
    [currentTraceView?.phase, traceContextMatches, tracePages],
  );
  const historicalActive = traceCandles.length > 0;
  const indicatorKeys = useMemo(
    () =>
      Array.from(
        new Set(
          tracePoints.flatMap((point) =>
            Object.keys(point.indicators).filter((key) =>
              Number.isFinite(point.indicators[key]),
            ),
          ),
        ),
      ).filter((key) =>
        /^(sma:\d+|bollinger_bands:\d+:[\d.]+:(lower|upper)|support_resistance:\d+:(support|resistance))$/.test(
          key,
        ),
      ),
    [tracePoints],
  );
  const latestTracePoint: TracePoint | null = tracePoints.at(-1) ?? null;
  const traceSnapshot = useMemo<TraceChartSnapshot | null>(() => {
    if (selectedTrace === null || tracePhase === null) return null;
    return {
      experimentId: selectedTrace.identity.id,
      phase: tracePhase,
      status: traceStatus,
      loadedCandleStart: traceCandles[0]?.open_time ?? null,
      loadedCandleEnd: traceCandles.at(-1)?.open_time ?? null,
      loadedCandleCount: traceCandles.length,
      latestPoint: latestTracePoint,
      pageError: currentTraceView?.pageError ?? null,
      pageErrorIndex: currentTraceView?.pageErrorIndex ?? null,
      error: currentTraceView?.error ?? selectedTrace.error ?? null,
    };
  }, [
    currentTraceView?.error,
    currentTraceView?.pageError,
    currentTraceView?.pageErrorIndex,
    latestTracePoint,
    selectedTrace,
    traceCandles,
    tracePhase,
    traceStatus,
  ]);

  useEffect(() => {
    const controller = new AbortController();
    setMarket((current) => ({
      candles: current.candles.filter(
        (candle) =>
          candle.symbol === chart.symbol &&
          candle.timeframe === chart.timeframe,
      ),
      loading: true,
      error: null,
    }));
    async function loadHistory() {
      try {
        const response = await fetch(
          historyUrl(chart.symbol, chart.timeframe),
          { signal: controller.signal },
        );
        if (!response.ok) {
          let detail = response.statusText;
          try {
            const body: unknown = await response.json();
            if (
              typeof body === "object" &&
              body !== null &&
              "detail" in body &&
              typeof body.detail === "string"
            ) {
              detail = body.detail;
            }
          } catch {
            // Keep the HTTP status text when the error body is not JSON.
          }
          throw new Error(detail || `HTTP ${response.status}`);
        }

        const body: unknown = await response.json();
        if (!Array.isArray(body)) {
          throw new Error("The candle response was not a list.");
        }
        const candles = body.map(normalizeCandle);
        if (
          candles.some((candle) => candle === null) ||
          candles.some(
            (candle) =>
              candle?.symbol !== chart.symbol ||
              candle.timeframe !== chart.timeframe,
          )
        ) {
          throw new Error("The candle response did not match this chart.");
        }
        if (controller.signal.aborted) return;
        setMarket({
          candles: candles as Candle[],
          loading: false,
          error: null,
        });
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }
        setMarket((current) => ({
          candles: current.candles.filter(
            (candle) =>
              candle.symbol === chart.symbol &&
              candle.timeframe === chart.timeframe,
          ),
          loading: false,
          error:
            error instanceof Error
              ? error.message
              : "Market data could not be loaded.",
        }));
      }
    }

    void loadHistory();
    return () => controller.abort();
  }, [chart.symbol, chart.timeframe, historyRefreshKey]);

  useEffect(() => {
    setLiveCandles([]);
  }, [chart.symbol, chart.timeframe]);

  useEffect(() => {
    if (
      liveCandle === null ||
      liveCandle.symbol !== chart.symbol ||
      liveCandle.timeframe !== chart.timeframe
    ) {
      return;
    }
    setLiveCandles((current) =>
      mergeCandles(current, liveCandle).slice(-HISTORY_CANDLE_COUNT),
    );
  }, [chart.symbol, chart.timeframe, liveCandle]);

  useEffect(() => {
    const controller = new AbortController();
    traceControllerRef.current = controller;
    const { signal } = controller;
    let disposed = false;

    function updateTraceView(view: TraceViewState) {
      if (!disposed && !signal.aborted) setTraceView(view);
    }

    if (selectedTrace === null) {
      updateTraceView(emptyTraceView());
    } else if (!traceContextMatches) {
      updateTraceView({
        ...emptyTraceView(),
        experimentId: selectedTrace.identity.id,
        phase: "context_mismatch",
      });
    } else if (selectedTrace.launchState === "context_mismatch") {
      updateTraceView({
        ...emptyTraceView(),
        experimentId: selectedTrace.identity.id,
        phase: "context_mismatch",
      });
    } else if (selectedTrace.launchState === "submitting") {
      updateTraceView({
        ...emptyTraceView(),
        experimentId: selectedTrace.identity.id,
        phase: "submitting",
      });
    } else if (selectedTrace.launchState === "error") {
      updateTraceView({
        ...emptyTraceView(),
        experimentId: selectedTrace.identity.id,
        phase: "error",
        error: selectedTrace.error ?? "Trace request failed.",
      });
    } else {
      updateTraceView({
        ...emptyTraceView(),
        experimentId: selectedTrace.identity.id,
        phase: "checking",
        status: selectedTrace.status ?? null,
      });
      void (async () => {
        let status = selectedTrace.status;
        try {
          if (
            status === undefined ||
            status.status === "pending" ||
            status.status === "not_requested"
          ) {
            let waitBeforeNextRead = false;
            while (true) {
              if (waitBeforeNextRead) await waitForTrace(signal);
              if (signal.aborted) return;
              const response = await fetch(
                traceStatusUrl(selectedTrace.identity.id),
                { signal },
              );
              status = parseTraceStatus(
                await readTraceJson(response),
                selectedTrace.identity,
              );
              if (status.status !== "pending") break;
              waitBeforeNextRead = true;
              updateTraceView({
                ...emptyTraceView(),
                experimentId: selectedTrace.identity.id,
                phase: "pending",
                status,
              });
            }
          }
          if (signal.aborted) return;
          if (status.status === "not_requested") {
            updateTraceView({
              ...emptyTraceView(),
              experimentId: selectedTrace.identity.id,
              phase: "not_requested",
              status,
            });
            return;
          }
          if (status.status === "unavailable") {
            updateTraceView({
              ...emptyTraceView(),
              experimentId: selectedTrace.identity.id,
              phase: "unavailable",
              status,
            });
            return;
          }
          if (status.status === "failed") {
            updateTraceView({
              ...emptyTraceView(),
              experimentId: selectedTrace.identity.id,
              phase: "failed",
              status,
            });
            return;
          }
          if (status.status !== "available") return;
          const availableStatus = status;
          updateTraceView({
            ...emptyTraceView(),
            experimentId: selectedTrace.identity.id,
            phase: "loading_pages",
            status: availableStatus,
          });
          const indexes = initialTracePageIndexes(availableStatus.page_count);
          const pages = await Promise.all(
            indexes.map((index) =>
              fetchTracePage(selectedTrace, availableStatus, index, signal),
            ),
          );
          if (signal.aborted) return;
          mergeTracePages(pages);
          updateTraceView({
            experimentId: selectedTrace.identity.id,
            phase: "available",
            status: availableStatus,
            pages,
            pageLoading: null,
            pageError: null,
            pageErrorIndex: null,
            error: null,
          });
        } catch (cause: unknown) {
          if (signal.aborted) return;
          if (status?.status === "available") {
            updateTraceView({
              experimentId: selectedTrace.identity.id,
              phase: "available",
              status,
              pages: [],
              pageLoading: null,
              pageError:
                cause instanceof Error
                  ? cause.message
                  : "Unable to load historical pages.",
              pageErrorIndex: null,
              error: null,
            });
            return;
          }
          updateTraceView({
            ...emptyTraceView(),
            experimentId: selectedTrace.identity.id,
            phase: "error",
            status: status ?? null,
            error:
              cause instanceof Error
                ? cause.message
                : "Unable to read historical trace status.",
          });
        }
      })();
    }

    return () => {
      disposed = true;
      controller.abort();
      if (traceControllerRef.current === controller) {
        traceControllerRef.current = null;
      }
    };
  }, [chart.symbol, chart.timeframe, selectedTrace, traceContextMatches]);

  useEffect(() => {
    if (traceSnapshot !== null) {
      onTraceSnapshotChange?.(chart.id, traceSnapshot);
    }
  }, [chart.id, onTraceSnapshotChange, traceSnapshot]);

  useEffect(() => {
    const container = containerRef.current;
    if (container === null) {
      return;
    }

    const instance = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "#ffffff" },
        textColor: "#5b616e",
        fontFamily: '"JetBrains Mono", ui-monospace, monospace',
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "#eef0f3" },
        horzLines: { color: "#eef0f3" },
      },
      rightPriceScale: { borderColor: "#dee1e6" },
      timeScale: {
        borderColor: "#dee1e6",
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: { color: "#c7ccd4" },
        horzLine: { color: "#c7ccd4" },
      },
    });
    chartRef.current = instance;
    const candles = instance.addSeries(CandlestickSeries, {
      upColor: "#05b169",
      downColor: "#cf202f",
      borderUpColor: "#05b169",
      borderDownColor: "#cf202f",
      wickUpColor: "#05b169",
      wickDownColor: "#cf202f",
      priceLineVisible: true,
    });
    const volume = instance.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      base: 0,
    });
    const historicalCandles = instance.addSeries(CandlestickSeries, {
      upColor: "#05b169",
      downColor: "#cf202f",
      borderUpColor: "#05b169",
      borderDownColor: "#cf202f",
      wickUpColor: "#05b169",
      wickDownColor: "#cf202f",
      priceLineVisible: false,
      lastValueVisible: false,
      visible: false,
    });
    const historicalVolume = instance.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      base: 0,
      visible: false,
    });
    instance.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
      visible: false,
    });
    candleSeriesRef.current = candles;
    volumeSeriesRef.current = volume;
    traceCandleSeriesRef.current = historicalCandles;
    traceVolumeSeriesRef.current = historicalVolume;
    markersRef.current = createSeriesMarkers(candles);
    traceMarkersRef.current = createSeriesMarkers(historicalCandles);
    timeScaleRef.current = instance.timeScale();

    return () => {
      markersRef.current?.detach();
      traceMarkersRef.current?.detach();
      instance.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
      traceCandleSeriesRef.current = null;
      traceVolumeSeriesRef.current = null;
      markersRef.current = null;
      traceMarkersRef.current = null;
      timeScaleRef.current = null;
      renderedCandlesRef.current = [];
    };
  }, []);

  useEffect(() => {
    const instance = chartRef.current;
    if (!instance) return;
    const isDark = theme === "dark";
    instance.applyOptions?.({
      layout: {
        background: {
          type: ColorType.Solid,
          color: isDark ? "#121417" : "#ffffff",
        },
        textColor: isDark ? "#a8acb3" : "#5b616e",
      },
      grid: {
        vertLines: { color: isDark ? "#1e2127" : "#eef0f3" },
        horzLines: { color: isDark ? "#1e2127" : "#eef0f3" },
      },
      rightPriceScale: { borderColor: isDark ? "#262a33" : "#dee1e6" },
      timeScale: { borderColor: isDark ? "#262a33" : "#dee1e6" },
      crosshair: {
        vertLine: { color: isDark ? "#383e4b" : "#c7ccd4" },
        horzLine: { color: isDark ? "#383e4b" : "#c7ccd4" },
      },
    });
  }, [theme]);

  useEffect(() => {
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (candleSeries === null || volumeSeries === null) {
      return;
    }
    const previous = renderedCandlesRef.current;
    const previousLatest = previous.at(-1);
    const latest = candles.at(-1);
    const canUpdate =
      latest !== undefined &&
      previousLatest !== undefined &&
      previousLatest.symbol === latest.symbol &&
      previousLatest.timeframe === latest.timeframe &&
      Date.parse(latest.open_time) >= Date.parse(previousLatest.open_time) &&
      (previous.length === candles.length ||
        previous.length === candles.length - 1) &&
      candles.slice(0, -1).every((candle, index) => candle === previous[index]);
    if (canUpdate) {
      candleSeries.update(candleData(latest));
      volumeSeries.update(volumeData(latest) ?? { time: timestamp(latest) });
    } else {
      candleSeries.setData(candles.map(candleData));
      volumeSeries.setData(
        candles.map(
          (candle) => volumeData(candle) ?? { time: timestamp(candle) },
        ),
      );
    }
    renderedCandlesRef.current = candles;
  }, [candles]);

  useEffect(() => {
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    const traceCandleSeries = traceCandleSeriesRef.current;
    const traceVolumeSeries = traceVolumeSeriesRef.current;
    if (
      candleSeries === null ||
      volumeSeries === null ||
      traceCandleSeries === null ||
      traceVolumeSeries === null
    ) {
      return;
    }
    const traceExperimentId = historicalActive
      ? (selectedTrace?.identity.id ?? null)
      : null;
    const previousVisibleRange =
      traceExperimentId !== null &&
      traceViewportExperimentRef.current === traceExperimentId
        ? (timeScaleRef.current?.getVisibleRange() ?? null)
        : null;
    candleSeries.applyOptions({ visible: !traceContextMatches });
    volumeSeries.applyOptions({ visible: !traceContextMatches });
    traceCandleSeries.applyOptions({ visible: historicalActive });
    traceVolumeSeries.applyOptions({ visible: historicalActive });
    traceCandleSeries.setData(traceCandles.map(candleData));
    traceVolumeSeries.setData(
      traceCandles
        .map(volumeData)
        .filter((candle): candle is HistogramData<Time> => candle !== null),
    );
    if (historicalActive) {
      if (previousVisibleRange !== null) {
        timeScaleRef.current?.setVisibleRange(previousVisibleRange);
      } else {
        timeScaleRef.current?.fitContent();
      }
    }
    traceViewportExperimentRef.current = traceExperimentId;
  }, [
    historicalActive,
    selectedTrace?.identity.id,
    traceCandles,
    traceContextMatches,
  ]);

  useEffect(() => {
    const instance = chartRef.current;
    if (instance === null || !historicalActive || !traceContextMatches) return;
    const pointsByTime = new Map(
      tracePoints.map((point) => [Date.parse(point.candle_open_time), point]),
    );
    const lines = indicatorKeys.map((key) => {
      const series = instance.addSeries(LineSeries, {
        title: key,
        color: key.startsWith("sma:") ? "#285E61" : "#5C666B",
        lineWidth: key.startsWith("sma:") ? 2 : 1,
        lineStyle: key.startsWith("sma:")
          ? LineStyle.Solid
          : key.startsWith("bollinger_bands:")
            ? LineStyle.Dashed
            : LineStyle.Dotted,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      series.setData(
        traceCandles.map((candle) => {
          const time = timestamp(candle);
          const value = pointsByTime.get(Date.parse(candle.open_time))
            ?.indicators[key];
          return Number.isFinite(value) ? { time, value } : { time };
        }),
      );
      return series;
    });
    return () => {
      if (chartRef.current === instance)
        for (const series of lines) instance.removeSeries(series);
    };
  }, [
    historicalActive,
    traceContextMatches,
    tracePoints,
    traceCandles,
    indicatorKeys,
  ]);

  useEffect(() => {
    const markers: SeriesMarker<Time>[] = tracePoints
      .filter((point) => point.signal !== "HOLD")
      .map((point) => {
        if (point.signal === "BUY") {
          return {
            time: Math.floor(
              Date.parse(point.candle_open_time) / 1000,
            ) as UTCTimestamp,
            position: "belowBar",
            color: "#1E7A52",
            shape: "arrowUp",
            text: "",
          };
        }
        if (point.signal === "SELL") {
          return {
            time: Math.floor(
              Date.parse(point.candle_open_time) / 1000,
            ) as UTCTimestamp,
            position: "aboveBar",
            color: "#B23A48",
            shape: "arrowDown",
            text: "",
          };
        }
        return {
          time: Math.floor(
            Date.parse(point.candle_open_time) / 1000,
          ) as UTCTimestamp,
          position: "inBar",
          color: "#5C666B",
          shape: "circle",
          text: "",
        };
      });
    const byOpenTime = new Map(
      traceCandles.map((candle) => [Date.parse(candle.open_time), candle]),
    );
    const executions = (selectedTrace?.trades ?? []).flatMap((trade) =>
      executionMarkers(
        trade,
        byOpenTime,
        chart.timeframe,
        selectedTrade?.experimentId === selectedTrace?.identity.id &&
          selectedTrade?.trade.side === trade.side &&
          Date.parse(selectedTrade.trade.entry_time) ===
            Date.parse(trade.entry_time) &&
          Date.parse(selectedTrade.trade.exit_time) ===
            Date.parse(trade.exit_time),
      ),
    );
    traceMarkersRef.current?.setMarkers(
      [...markers, ...executions].sort(
        (left, right) => Number(left.time) - Number(right.time),
      ),
    );
  }, [
    chart.timeframe,
    selectedTrace?.trades,
    selectedTrace?.identity.id,
    selectedTrade,
    traceCandles,
    tracePoints,
  ]);

  function handleSymbolChange(event: ChangeEvent<HTMLSelectElement>) {
    const symbol = event.target.value;
    if (isSupportedSymbol(symbol)) {
      onSymbolChange(chart.id, symbol);
    }
  }

  const displayedCandles = traceOwnsChart ? traceCandles : candles;
  const latest = displayedCandles.at(-1) ?? null;
  const hasVolumeGap = displayedCandles.some(
    (candle) => candle.volume === null,
  );
  const stale = !traceOwnsChart && latest !== null && !connected;
  const matchingTrade =
    selectedTrade?.symbol === chart.symbol &&
    selectedTrade.timeframe === chart.timeframe &&
    (!traceOwnsChart ||
      selectedTrade.experimentId === selectedTrace.identity.id)
      ? selectedTrade.trade
      : null;
  const loaded = traceOwnsChart
    ? historicalActive
    : !market.loading && market.error === null;
  const tradeMarkers =
    matchingTrade && loaded
      ? executionMarkers(
          matchingTrade,
          new Map(
            displayedCandles.map((candle) => [
              Date.parse(candle.open_time),
              candle,
            ]),
          ),
          chart.timeframe,
        )
      : [];
  const hasTradeMarkers = tradeMarkers.length > 0;
  useEffect(() => {
    // Leave room for centered marker labels near the newest candle.
    timeScaleRef.current?.applyOptions({
      rightOffsetPixels: hasTradeMarkers ? 72 : 0,
    });
  }, [hasTradeMarkers]);

  const missing =
    matchingTrade && loaded && tradeMarkers.length < 2
      ? tradeMarkers.length === 0
        ? "Entry and exit outside loaded history"
        : tradeMarkers[0].text?.startsWith("Entry")
          ? "Exit outside loaded history"
          : "Entry outside loaded history"
      : null;
  const traceWindowVisible =
    tracePhase === "available" &&
    traceStatus?.status === "available" &&
    tracePages.length > 0;
  const loadedPageIndexes = tracePages.map((page) => page.page_index);
  const olderPageIndex =
    traceStatus?.status === "available"
      ? adjacentTracePageIndex(
          loadedPageIndexes,
          traceStatus.page_count,
          "older",
        )
      : null;
  const newerPageIndex =
    traceStatus?.status === "available"
      ? adjacentTracePageIndex(
          loadedPageIndexes,
          traceStatus.page_count,
          "newer",
        )
      : null;
  const traceStateMessage =
    tracePhase === "context_mismatch"
      ? {
          title: "Context mismatch",
          description: `Experiment ${selectedTrace?.identity.symbol} ${selectedTrace?.identity.timeframe}. This chart is ${chart.symbol} ${chart.timeframe}. Its signals, levels, and trades are not shown here.`,
        }
      : tracePhase === "submitting"
        ? {
            title: "Requesting historical trace…",
            description: "The selected experiment is being queued.",
          }
        : tracePhase === "checking" || tracePhase === "pending"
          ? {
              title: "Building historical trace…",
              description: "Waiting for the verified experiment pages.",
            }
          : tracePhase === "loading_pages"
            ? {
                title: "Loading historical pages…",
                description: "Live candles are hidden while trace pages load.",
              }
            : tracePhase === "not_requested"
              ? {
                  title: "No trace has been requested",
                  description:
                    "Select Build and view historical trace in Discovery.",
                }
              : tracePhase === "unavailable"
                ? {
                    title: "Trace unavailable",
                    description:
                      traceStatus?.status === "unavailable"
                        ? traceStatus.reason
                        : "The selected experiment has no verified historical trace.",
                  }
                : tracePhase === "failed"
                  ? {
                      title: "Trace build failed",
                      description:
                        traceStatus?.status === "failed"
                          ? traceStatus.error
                          : "The trace could not be built.",
                    }
                  : tracePhase === "error"
                    ? {
                        title: "Trace request failed",
                        description:
                          selectedTrace?.error ??
                          currentTraceView?.error ??
                          "The trace service could not be reached.",
                      }
                    : tracePhase === "available" && !traceWindowVisible
                      ? {
                          title: "Historical pages unavailable",
                          description:
                            currentTraceView?.pageError ??
                            "The verified trace pages could not be loaded.",
                        }
                      : null;

  async function loadAdjacentTracePage(direction: "older" | "newer") {
    const currentStatus = traceStatus;
    const controller = traceControllerRef.current;
    if (
      currentStatus?.status !== "available" ||
      controller === null ||
      selectedTrace === null ||
      traceView.pageLoading !== null
    ) {
      return;
    }
    const pageIndex = adjacentTracePageIndex(
      tracePages.map((page) => page.page_index),
      currentStatus.page_count,
      direction,
    );
    if (pageIndex === null) return;
    setTraceView((current) =>
      current.experimentId === selectedTrace?.identity.id
        ? {
            ...current,
            pageLoading: pageIndex,
            pageError: null,
            pageErrorIndex: null,
          }
        : current,
    );
    try {
      const page = await fetchTracePage(
        selectedTrace,
        currentStatus,
        pageIndex,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setTraceView((current) => {
        if (current.experimentId !== selectedTrace?.identity.id) return current;
        const pages = [...current.pages, page].sort(
          (left, right) => left.page_index - right.page_index,
        );
        mergeTracePages(pages);
        return {
          ...current,
          phase: "available",
          pages,
          pageLoading: null,
          pageError: null,
          pageErrorIndex: null,
        };
      });
    } catch (cause: unknown) {
      if (controller.signal.aborted) return;
      setTraceView((current) =>
        current.experimentId === selectedTrace?.identity.id
          ? {
              ...current,
              pageLoading: null,
              pageError:
                cause instanceof Error
                  ? `Page ${pageIndex} could not be loaded: ${cause.message}`
                  : `Page ${pageIndex} could not be loaded.`,
              pageErrorIndex: pageIndex,
            }
          : current,
      );
    }
  }

  async function retryNewestTracePages() {
    const currentStatus = traceStatus;
    const controller = traceControllerRef.current;
    if (
      currentStatus?.status !== "available" ||
      controller === null ||
      selectedTrace === null
    ) {
      return;
    }
    const retryIndex = traceView.pageErrorIndex;
    setTraceView((current) =>
      current.experimentId === selectedTrace?.identity.id
        ? {
            ...current,
            pageLoading: retryIndex ?? -1,
            pageError: null,
            pageErrorIndex: null,
          }
        : current,
    );
    try {
      const fetchedPages = await Promise.all(
        (retryIndex === null
          ? initialTracePageIndexes(currentStatus.page_count)
          : [retryIndex]
        ).map((index) =>
          fetchTracePage(
            selectedTrace,
            currentStatus,
            index,
            controller.signal,
          ),
        ),
      );
      if (controller.signal.aborted) return;
      const pages =
        retryIndex === null
          ? fetchedPages
          : [...tracePages, ...fetchedPages].sort(
              (left, right) => left.page_index - right.page_index,
            );
      mergeTracePages(pages);
      setTraceView((current) =>
        current.experimentId === selectedTrace?.identity.id
          ? {
              ...current,
              phase: "available",
              pages,
              pageLoading: null,
              pageError: null,
              pageErrorIndex: null,
            }
          : current,
      );
    } catch (cause: unknown) {
      if (controller.signal.aborted) return;
      setTraceView((current) =>
        current.experimentId === selectedTrace?.identity.id
          ? {
              ...current,
              pageLoading: null,
              pageError:
                cause instanceof Error
                  ? retryIndex === null
                    ? cause.message
                    : `Page ${retryIndex} could not be loaded: ${cause.message}`
                  : retryIndex === null
                    ? "Unable to load the newest historical pages."
                    : `Page ${retryIndex} could not be loaded.`,
              pageErrorIndex: retryIndex,
            }
          : current,
      );
    }
  }

  useEffect(() => {
    markersRef.current?.setMarkers(traceOwnsChart ? [] : tradeMarkers);
  }, [
    chart.symbol,
    chart.timeframe,
    market,
    candles,
    selectedTrade,
    traceOwnsChart,
  ]);

  return (
    <article
      className={`chart-card${stale ? " stale" : ""}`}
      aria-labelledby={titleId}
    >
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
              <Select
                aria-label={`Chart ${chart.id} symbol`}
                value={chart.symbol}
                onChange={handleSymbolChange}
              >
                {SUPPORTED_SYMBOLS.map((symbol) => (
                  <option key={symbol} value={symbol}>
                    {symbol}
                  </option>
                ))}
              </Select>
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
        {matchingTrade && (
          <button
            type="button"
            className="text-button trade-clear"
            aria-label="Clear selected trade"
            onClick={onClearTrade}
          >
            Clear
          </button>
        )}
        {selectedTrace !== null && (
          <button
            type="button"
            className="text-button trace-clear"
            aria-label="Clear historical trace"
            onClick={onClearTrace}
          >
            Clear trace
          </button>
        )}
      </header>
      <div className="chart-body">
        <div
          ref={containerRef}
          className="chart-canvas"
          aria-label={`${chart.symbol} ${chart.timeframe} candlestick and volume chart`}
        />
        {!traceOwnsChart && market.loading && candles.length === 0 && (
          <div className="chart-message" role="status">
            Loading {chart.symbol} {chart.timeframe} candles…
          </div>
        )}
        {!traceOwnsChart &&
          !market.loading &&
          market.error !== null &&
          candles.length === 0 && (
            <div className="chart-message chart-error" role="alert">
              <strong>
                Unable to load {chart.symbol} {chart.timeframe}
              </strong>
              <span>{market.error}</span>
            </div>
          )}
        {!traceOwnsChart &&
          !market.loading &&
          market.error !== null &&
          candles.length > 0 && (
            <div className="trade-history-error" role="status">
              History unavailable · {market.error}
            </div>
          )}
        {!traceOwnsChart &&
          !market.loading &&
          market.error === null &&
          candles.length === 0 && (
            <div className="chart-message" role="status">
              <strong>No market data</strong>
              <span>
                Waiting for the {chart.symbol} {chart.timeframe} feed.
              </span>
            </div>
          )}
        {traceStateMessage !== null && (
          <div
            className={`trace-state${tracePhase === "context_mismatch" ? " trace-state-mismatch" : ""}`}
            role={
              tracePhase === "error" ||
              tracePhase === "unavailable" ||
              tracePhase === "failed"
                ? "alert"
                : "status"
            }
            aria-live="polite"
          >
            <strong>{traceStateMessage.title}</strong>
            <span>{traceStateMessage.description}</span>
            {tracePhase === "available" && currentTraceView?.pageError && (
              <button
                className="text-button"
                type="button"
                onClick={() => void retryNewestTracePages()}
              >
                Retry historical pages
              </button>
            )}
            {selectedTrace !== null && (
              <button
                className="text-button"
                type="button"
                onClick={onClearTrace}
              >
                Clear historical trace
              </button>
            )}
          </div>
        )}
        {traceWindowVisible && traceStatus?.status === "available" && (
          <section
            className="trace-window"
            role="region"
            aria-label="Historical trace window"
          >
            <div className="trace-window-heading">
              <strong>Historical</strong>
              <span>
                {traceStatus.point_count.toLocaleString()} engine points
              </span>
              <span className="spacer" />
              <button
                className="text-button"
                type="button"
                aria-expanded={historyExpanded}
                aria-controls={`chart-${chart.id}-history-details`}
                onClick={() => setHistoryExpanded((expanded) => !expanded)}
              >
                History details
              </button>
              <button
                className="text-button"
                type="button"
                onClick={onClearTrace}
              >
                Clear trace
              </button>
            </div>
            {indicatorKeys.length > 0 && (
              <ul
                className="chart-indicator-legend"
                aria-label="Chart indicators"
              >
                {indicatorKeys.some((key) => key.startsWith("sma:")) && (
                  <li className="indicator-sma">SMA</li>
                )}
                {indicatorKeys.some((key) =>
                  key.startsWith("bollinger_bands:"),
                ) && <li className="indicator-bollinger">Bollinger</li>}
                {indicatorKeys.some((key) =>
                  key.startsWith("support_resistance:"),
                ) && (
                  <li className="indicator-support">Support / Resistance</li>
                )}
              </ul>
            )}
            <div
              id={`chart-${chart.id}-history-details`}
              className="trace-details"
              hidden={!historyExpanded}
            >
              <div className="trace-bounds">
                <div>
                  <span>Loaded candles</span>
                  <strong>
                    {formatTraceTime(traceCandles[0].open_time)} —{" "}
                    {formatTraceTime(traceCandles.at(-1)!.open_time)}
                  </strong>
                </div>
                <div>
                  <span>Complete dataset</span>
                  <strong>
                    {formatTraceTime(traceStatus.candle_start)} —{" "}
                    {formatTraceTime(traceStatus.candle_end)}
                  </strong>
                </div>
              </div>
              <div className="trace-window-navigation">
                <span>
                  {olderPageIndex !== null
                    ? "Older pages are not yet loaded."
                    : "Earliest page loaded."}
                  {newerPageIndex !== null &&
                    " Newer pages are not yet loaded."}
                </span>
                <div role="group" aria-label="Historical page navigation">
                  <button
                    className="button trace-page-button"
                    type="button"
                    disabled={
                      olderPageIndex === null ||
                      currentTraceView?.pageLoading !== null
                    }
                    onClick={() => void loadAdjacentTracePage("older")}
                  >
                    {olderPageIndex !== null &&
                    currentTraceView?.pageLoading === olderPageIndex
                      ? "Loading older…"
                      : "Load older historical page"}
                  </button>
                  <button
                    className="button trace-page-button"
                    type="button"
                    disabled={
                      newerPageIndex === null ||
                      currentTraceView?.pageLoading !== null
                    }
                    onClick={() => void loadAdjacentTracePage("newer")}
                  >
                    {newerPageIndex !== null &&
                    currentTraceView?.pageLoading === newerPageIndex
                      ? "Loading newer…"
                      : "Load newer historical page"}
                  </button>
                </div>
              </div>
              {currentTraceView?.pageError && (
                <p className="trace-page-error" role="alert">
                  {currentTraceView.pageError}{" "}
                  <button
                    className="text-button"
                    type="button"
                    onClick={() => void retryNewestTracePages()}
                  >
                    Retry page
                    {currentTraceView.pageErrorIndex === null
                      ? "s"
                      : ` ${currentTraceView.pageErrorIndex}`}
                  </button>
                </p>
              )}
            </div>
          </section>
        )}
      </div>
      <footer className="chart-foot">
        {traceOwnsChart ? (
          <span>Historical trace · live feed kept separate</span>
        ) : stale ? (
          <span className="stale-chip">Stale · showing last candle</span>
        ) : (
          <span>{connected ? "Live feed" : "Disconnected"}</span>
        )}
        <span className="spacer" />
        {latest === null ? (
          <span>
            {chart.symbol} · {chart.timeframe}
          </span>
        ) : (
          <>
            <span>
              Close <strong>{numeric(latest.close).toLocaleString()}</strong>
            </span>
            <span>
              O <strong>{numeric(latest.open).toLocaleString()}</strong>
            </span>
            <span>
              H <strong>{numeric(latest.high).toLocaleString()}</strong>
            </span>
            <span>
              L <strong>{numeric(latest.low).toLocaleString()}</strong>
            </span>
            <span>
              Vol{" "}
              <strong>
                {latest.volume === null
                  ? "Unavailable"
                  : numeric(latest.volume).toLocaleString()}
              </strong>
            </span>
          </>
        )}
        {hasVolumeGap && (
          <span className="volume-gap" role="status">
            Volume gap
          </span>
        )}
      </footer>
      {missing && (
        <div className="trade-unmapped" role="status">
          {missing}
        </div>
      )}
    </article>
  );
}
