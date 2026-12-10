import { describe, expect, it } from "vitest";

import {
  DEFAULT_CHART_CONTEXTS,
  SUPPORTED_SYMBOLS,
  SUPPORTED_TIMEFRAMES,
  isSupportedSymbol,
  isSupportedTimeframe,
  updateChartContext,
} from "./chartContext";

describe("chart contexts", () => {
  it("starts with four charts at the approved default timeframes", () => {
    expect(DEFAULT_CHART_CONTEXTS).toHaveLength(4);
    expect(DEFAULT_CHART_CONTEXTS.map((chart) => chart.timeframe)).toEqual([
      "5m",
      "15m",
      "1h",
      "4h",
    ]);
    expect(new Set(DEFAULT_CHART_CONTEXTS.map((chart) => chart.id)).size).toBe(
      4,
    );
  });

  it("changes only the selected chart", () => {
    const updated = updateChartContext(DEFAULT_CHART_CONTEXTS, 2, {
      symbol: "ETHUSDT",
      timeframe: "5m",
    });

    expect(updated[1]).toMatchObject({
      id: 2,
      symbol: "ETHUSDT",
      timeframe: "5m",
    });
    expect(updated[0]).toBe(DEFAULT_CHART_CONTEXTS[0]);
    expect(updated[2]).toBe(DEFAULT_CHART_CONTEXTS[2]);
    expect(updated[3]).toBe(DEFAULT_CHART_CONTEXTS[3]);
  });

  it("accepts only the supported symbols and timeframes", () => {
    for (const symbol of SUPPORTED_SYMBOLS) {
      expect(isSupportedSymbol(symbol)).toBe(true);
    }
    for (const timeframe of SUPPORTED_TIMEFRAMES) {
      expect(isSupportedTimeframe(timeframe)).toBe(true);
    }

    expect(isSupportedSymbol("DOGEUSDT")).toBe(false);
    expect(isSupportedTimeframe("30m")).toBe(false);
  });
});
