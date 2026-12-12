import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  type HistogramData,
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
  contextCandles,
  mergeCandles,
  normalizeCandle,
  TIMEFRAME_MILLISECONDS,
  type Candle,
  type SelectedTrade,
} from "../market/marketData";

interface ChartPanelProps {
  chart: ChartContext;
  connected: boolean;
  liveCandle: Candle | null;
  historyRefreshKey: number;
  selectedTrade?: SelectedTrade | null;
  onClearTrade?: () => void;
  onSymbolChange: (id: number, symbol: SupportedSymbol) => void;
  onTimeframeChange: (id: number, timeframe: SupportedTimeframe) => void;
}

interface MarketState {
  candles: Candle[];
  loading: boolean;
  error: string | null;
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

export function ChartPanel({
  chart,
  connected,
  liveCandle,
  historyRefreshKey,
  selectedTrade = null,
  onClearTrade,
  onSymbolChange,
  onTimeframeChange,
}: ChartPanelProps) {
  const titleId = `chart-${chart.id}-title`;
  const containerRef = useRef<HTMLDivElement>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const timeScaleRef = useRef<ITimeScaleApi<Time> | null>(null);
  const lastRenderedTimeRef = useRef<number | null>(null);
  const [market, setMarket] = useState<MarketState>({
    candles: [],
    loading: true,
    error: null,
  });
  const [latestLiveCandle, setLatestLiveCandle] = useState<Candle | null>(null);
  const contextMarketCandles = useMemo(
    () => contextCandles(market.candles, chart.symbol, chart.timeframe),
    [chart.symbol, chart.timeframe, market.candles],
  );
  const contextLiveCandle =
    latestLiveCandle?.symbol === chart.symbol &&
    latestLiveCandle.timeframe === chart.timeframe
      ? latestLiveCandle
      : null;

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
    setLatestLiveCandle(null);
  }, [chart.symbol, chart.timeframe]);

  useEffect(() => {
    if (
      liveCandle === null ||
      liveCandle.symbol !== chart.symbol ||
      liveCandle.timeframe !== chart.timeframe
    ) {
      return;
    }
    setLatestLiveCandle(liveCandle);
  }, [chart.symbol, chart.timeframe, liveCandle]);

  useEffect(() => {
    const container = containerRef.current;
    if (container === null) {
      return;
    }

    const instance = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "#FBFBF7" },
        textColor: "#5C666B",
        fontFamily: '"IBM Plex Mono", ui-monospace, monospace',
        attributionLogo: false,
      },
      grid: {
        vertLines: { color: "#E6E9E2" },
        horzLines: { color: "#E6E9E2" },
      },
      rightPriceScale: { borderColor: "#D2D7CF" },
      timeScale: {
        borderColor: "#D2D7CF",
        timeVisible: true,
        secondsVisible: false,
      },
      crosshair: {
        vertLine: { color: "#AEB6AE" },
        horzLine: { color: "#AEB6AE" },
      },
    });
    const candles = instance.addSeries(CandlestickSeries, {
      upColor: "#1E7A52",
      downColor: "#B23A48",
      borderUpColor: "#1E7A52",
      borderDownColor: "#B23A48",
      wickUpColor: "#1E7A52",
      wickDownColor: "#B23A48",
      priceLineVisible: true,
    });
    const volume = instance.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      base: 0,
    });
    instance.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
      visible: false,
    });
    candleSeriesRef.current = candles;
    volumeSeriesRef.current = volume;
    markersRef.current = createSeriesMarkers(candles);
    timeScaleRef.current = instance.timeScale();

    return () => {
      markersRef.current?.detach();
      instance.remove();
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
      markersRef.current = null;
      timeScaleRef.current = null;
      lastRenderedTimeRef.current = null;
    };
  }, []);

  useEffect(() => {
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (candleSeries === null || volumeSeries === null) {
      return;
    }
    candleSeries.setData(contextMarketCandles.map(candleData));
    volumeSeries.setData(
      contextMarketCandles
        .map(volumeData)
        .filter((candle): candle is HistogramData<Time> => candle !== null),
    );
    lastRenderedTimeRef.current =
      contextMarketCandles.length > 0
        ? Date.parse(
            contextMarketCandles[contextMarketCandles.length - 1].open_time,
          )
        : null;
  }, [contextMarketCandles]);

  useEffect(() => {
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (
      contextLiveCandle === null ||
      candleSeries === null ||
      volumeSeries === null ||
      contextLiveCandle.symbol !== chart.symbol ||
      contextLiveCandle.timeframe !== chart.timeframe
    ) {
      return;
    }
    const liveTime = Date.parse(contextLiveCandle.open_time);
    if (
      lastRenderedTimeRef.current !== null &&
      liveTime < lastRenderedTimeRef.current
    ) {
      return;
    }
    candleSeries.update(candleData(contextLiveCandle));
    const volumePoint = volumeData(contextLiveCandle);
    if (volumePoint === null) {
      volumeSeries.setData(
        contextMarketCandles
          .filter((candle) => candle.open_time !== contextLiveCandle.open_time)
          .map(volumeData)
          .filter((candle): candle is HistogramData<Time> => candle !== null),
      );
    } else {
      volumeSeries.update(volumePoint);
    }
    lastRenderedTimeRef.current = liveTime;
  }, [chart.symbol, chart.timeframe, contextLiveCandle, contextMarketCandles]);

  function handleSymbolChange(event: ChangeEvent<HTMLSelectElement>) {
    const symbol = event.target.value;
    if (isSupportedSymbol(symbol)) {
      onSymbolChange(chart.id, symbol);
    }
  }

  const candles =
    contextLiveCandle === null
      ? contextMarketCandles
      : mergeCandles(contextMarketCandles, contextLiveCandle);
  const latest = candles[candles.length - 1] ?? null;
  const hasVolumeGap = candles.some((candle) => candle.volume === null);
  const stale = latest !== null && !connected;
  const matchingTrade =
    selectedTrade?.symbol === chart.symbol &&
    selectedTrade.timeframe === chart.timeframe
      ? selectedTrade.trade
      : null;
  const loaded = !market.loading && market.error === null;
  const tradeMarkers: SeriesMarker<Time>[] = [];
  if (matchingTrade && loaded) {
    const entry = candles.find(
      (candle) =>
        Date.parse(candle.open_time) === Date.parse(matchingTrade.entry_time),
    );
    const exitTime = Date.parse(matchingTrade.exit_time);
    const interval = TIMEFRAME_MILLISECONDS[chart.timeframe];
    const exit = candles.find(
      (candle) =>
        Date.parse(candle.open_time) ===
        (matchingTrade.exit_reason === "end_of_data"
          ? exitTime - interval
          : exitTime),
    );
    if (entry)
      tradeMarkers.push({
        time: timestamp(entry),
        position: "belowBar",
        color: "#1F6B66",
        shape: "arrowUp",
        text: `Entry · ${new Date(matchingTrade.entry_time).toISOString().slice(11, 16)} UTC · ${numeric(matchingTrade.entry_price).toLocaleString("en-US")}`,
      });
    if (exit)
      tradeMarkers.push({
        time: timestamp(exit),
        position: "aboveBar",
        color: "#1F6B66",
        shape: "arrowDown",
        text: `Exit · ${new Date(matchingTrade.exit_time).toISOString().slice(11, 16)} UTC · ${numeric(matchingTrade.exit_price).toLocaleString("en-US")}`,
      });
    tradeMarkers.sort((a, b) => Number(a.time) - Number(b.time));
  }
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

  useEffect(() => {
    markersRef.current?.setMarkers(tradeMarkers);
  }, [chart.symbol, chart.timeframe, market, contextLiveCandle, selectedTrade]);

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
      </header>
      <div className="chart-body">
        <div
          ref={containerRef}
          className="chart-canvas"
          aria-label={`${chart.symbol} ${chart.timeframe} candlestick and volume chart`}
        />
        {market.loading && candles.length === 0 && (
          <div className="chart-message" role="status">
            Loading {chart.symbol} {chart.timeframe} candles…
          </div>
        )}
        {!market.loading && market.error !== null && candles.length === 0 && (
          <div className="chart-message chart-error" role="alert">
            <strong>
              Unable to load {chart.symbol} {chart.timeframe}
            </strong>
            <span>{market.error}</span>
          </div>
        )}
        {!market.loading && market.error !== null && candles.length > 0 && (
          <div className="trade-history-error" role="status">
            History unavailable · {market.error}
          </div>
        )}
        {!market.loading && market.error === null && candles.length === 0 && (
          <div className="chart-message" role="status">
            <strong>No market data</strong>
            <span>
              Waiting for the {chart.symbol} {chart.timeframe} feed.
            </span>
          </div>
        )}
      </div>
      <footer className="chart-foot">
        {stale ? (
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
