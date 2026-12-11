import { describe, expect, it } from "vitest";

import { contextCandles, type Candle } from "./marketData";

const candle: Candle = {
  symbol: "BTCUSDT",
  timeframe: "5m",
  open_time: "2026-12-11T16:25:00Z",
  open: 10,
  high: 12,
  low: 9,
  close: 11,
  volume: null,
  is_final: true,
};

describe("contextCandles", () => {
  it("excludes candles from another chart context", () => {
    expect(contextCandles([candle], "ETHUSDT", "5m")).toEqual([]);
    expect(contextCandles([candle], "BTCUSDT", "15m")).toEqual([]);
    expect(contextCandles([candle], "BTCUSDT", "5m")).toEqual([candle]);
  });
});
