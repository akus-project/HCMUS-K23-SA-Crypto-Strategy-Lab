import { describe, expect, it } from "vitest";

import {
  contextCandles,
  tradeExitOpenTime,
  type Candle,
  type StoredTrade,
} from "./marketData";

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

it("maps only terminal exits to their own candle open", () => {
  const trade: StoredTrade = {
    side: "long",
    entry_time: "2026-03-31T23:55:00Z",
    entry_price: 10,
    exit_time: "2026-04-01T00:00:00Z",
    exit_price: 11,
    quantity: 1,
    pnl: 1,
    fees: 0,
    exit_reason: "end_of_data",
  };
  expect(tradeExitOpenTime(trade, "5m")).toBe(
    Date.parse("2026-03-31T23:55:00Z"),
  );
  expect(tradeExitOpenTime({ ...trade, exit_reason: "signal" }, "5m")).toBe(
    Date.parse("2026-04-01T00:00:00Z"),
  );
});
