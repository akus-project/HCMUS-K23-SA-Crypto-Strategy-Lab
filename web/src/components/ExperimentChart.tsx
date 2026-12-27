import { useEffect, useRef } from "react";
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

import { useDocumentTheme } from "../lib/theme";
import {
  tradeExitOpenTime,
  type Candle,
  type StoredTrade,
} from "../market/marketData";

interface ExperimentChartProps {
  candles: readonly Candle[];
  selectedTrade: StoredTrade | null;
  ariaLabel?: string;
  height?: number;
}

function formatPrice(value: number): string {
  return value.toFixed(2);
}

export function ExperimentChart({
  candles,
  selectedTrade,
  ariaLabel = "Backtest price chart",
  height = 320,
}: ExperimentChartProps) {
  const theme = useDocumentTheme();
  const hostRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    const chart = createChart(host, {
      layout: {
        background: { type: ColorType.Solid, color: "#ffffff" },
        textColor: "#5b616e",
        fontFamily: '"JetBrains Mono", ui-monospace, monospace',
      },
      grid: {
        vertLines: { color: "#eef0f3" },
        horzLines: { color: "#eef0f3" },
      },
      rightPriceScale: { borderColor: "#dee1e6" },
      timeScale: { borderColor: "#dee1e6", timeVisible: true },
      width: host.clientWidth || 560,
      height,
    });
    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#05b169",
      downColor: "#cf202f",
      borderVisible: false,
      wickUpColor: "#05b169",
      wickDownColor: "#cf202f",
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
              chart.applyOptions?.({ width });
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
  }, [height]);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const isDark = theme === "dark";
    chart.applyOptions?.({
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
    });
  }, [theme]);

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
    if (!selectedTrade || candles.length === 0) {
      markers.setMarkers([]);
      return;
    }
    const candleTimes = new Set(
      candles.map((c) => Math.floor(Date.parse(c.open_time) / 1000)),
    );
    const entrySeconds = Math.floor(
      Date.parse(selectedTrade.entry_time) / 1000,
    );
    const exitSeconds = Math.floor(
      tradeExitOpenTime(selectedTrade, candles[0].timeframe) / 1000,
    );
    const nextMarkers: SeriesMarker<Time>[] = [];
    if (candleTimes.has(entrySeconds)) {
      nextMarkers.push({
        time: entrySeconds as UTCTimestamp,
        position: selectedTrade.side === "long" ? "belowBar" : "aboveBar",
        color: "#0052ff",
        shape: selectedTrade.side === "long" ? "arrowUp" : "arrowDown",
        text: `Entry ${formatPrice(selectedTrade.entry_price)}`,
      });
    }
    if (candleTimes.has(exitSeconds)) {
      nextMarkers.push({
        time: exitSeconds as UTCTimestamp,
        position: selectedTrade.side === "long" ? "aboveBar" : "belowBar",
        color: selectedTrade.pnl >= 0 ? "#05b169" : "#cf202f",
        shape: "circle",
        text: `Exit ${formatPrice(selectedTrade.exit_price)}`,
      });
    }
    nextMarkers.sort((a, b) => Number(a.time) - Number(b.time));
    markers.setMarkers(nextMarkers);
  }, [candles, selectedTrade]);

  return (
    <div ref={hostRef} className="backtest-chart-host" aria-label={ariaLabel} />
  );
}
