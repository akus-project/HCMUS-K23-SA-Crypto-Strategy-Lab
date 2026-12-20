import { useEffect, useRef } from "react";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  HistogramSeries,
  type UTCTimestamp,
} from "lightweight-charts";

import type { Candle } from "../market/marketData";

interface BacktestChartProps {
  candles: readonly Candle[];
  symbol: string;
  timeframe: string;
}

export function BacktestChart({
  candles,
  symbol,
  timeframe,
}: BacktestChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = createChart(container, {
      width: container.clientWidth || 640,
      height: container.clientHeight || 320,
      layout: {
        background: { type: ColorType.Solid, color: "#fbfbf7" },
        textColor: "#5c666b",
      },
      grid: {
        vertLines: { color: "#e6e9e2" },
        horzLines: { color: "#e6e9e2" },
      },
      timeScale: { timeVisible: true, secondsVisible: false },
    });
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#1e7a52",
      downColor: "#b23a48",
      borderVisible: false,
      wickUpColor: "#1e7a52",
      wickDownColor: "#b23a48",
    });
    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
    });
    chart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });

    const time = (candle: Candle) =>
      Math.floor(Date.parse(candle.open_time) / 1000) as UTCTimestamp;
    candleSeries.setData(
      candles.map((candle) => ({
        time: time(candle),
        open: Number(candle.open),
        high: Number(candle.high),
        low: Number(candle.low),
        close: Number(candle.close),
      })),
    );
    volumeSeries.setData(
      candles.flatMap((candle) =>
        candle.volume === null
          ? []
          : [
              {
                time: time(candle),
                value: Number(candle.volume),
                color:
                  Number(candle.close) >= Number(candle.open)
                    ? "rgba(30, 122, 82, 0.38)"
                    : "rgba(178, 58, 72, 0.38)",
              },
            ],
      ),
    );
    chart.timeScale().fitContent();

    const resize =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            chart.applyOptions({
              width: container.clientWidth || 640,
              height: container.clientHeight || 320,
            });
          });
    resize?.observe(container);
    return () => {
      resize?.disconnect();
      chart.remove();
    };
  }, [candles, symbol, timeframe]);

  return (
    <div
      ref={containerRef}
      className="chart-body backtest-chart-canvas"
      role="img"
      aria-label={`${symbol} ${timeframe} stored historical candles`}
    />
  );
}
