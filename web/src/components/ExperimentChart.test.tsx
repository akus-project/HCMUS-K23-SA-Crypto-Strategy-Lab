import { render, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import type { Candle, StoredTrade } from "../market/marketData";
import { ExperimentChart } from "./ExperimentChart";

const { setMarkers, setData } = vi.hoisted(() => ({
  setMarkers: vi.fn(),
  setData: vi.fn(),
}));

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  createSeriesMarkers: () => ({ setMarkers, detach: vi.fn() }),
  createChart: () => ({
    addSeries: () => ({ setData }),
    timeScale: () => ({ fitContent: vi.fn() }),
    applyOptions: vi.fn(),
    remove: vi.fn(),
  }),
}));

const finalCandle: Candle = {
  symbol: "BTCUSDT",
  timeframe: "5m",
  open_time: "2026-03-31T23:55:00Z",
  open: 100,
  high: 110,
  low: 90,
  close: 105,
  volume: 1,
  is_final: true,
};

const terminalTrade: StoredTrade = {
  side: "long",
  entry_time: "2026-03-31T23:55:00Z",
  entry_price: 100,
  exit_time: "2026-04-01T00:00:00Z",
  exit_price: 105,
  quantity: 1,
  pnl: 5,
  fees: 0,
  exit_reason: "end_of_data",
};

beforeEach(() => vi.clearAllMocks());

it("anchors a terminal close to the final candle without altering the trade time", async () => {
  render(
    <ExperimentChart candles={[finalCandle]} selectedTrade={terminalTrade} />,
  );

  await waitFor(() =>
    expect(setMarkers).toHaveBeenLastCalledWith([
      expect.objectContaining({
        time: Date.parse(finalCandle.open_time) / 1000,
      }),
      expect.objectContaining({
        time: Date.parse(finalCandle.open_time) / 1000,
        text: "Exit 105.00",
      }),
    ]),
  );
  expect(terminalTrade.exit_time).toBe("2026-04-01T00:00:00Z");
});

it("leaves an ordinary exit on its exact next-open candle", async () => {
  render(
    <ExperimentChart
      candles={[
        finalCandle,
        { ...finalCandle, open_time: "2026-04-01T00:00:00Z" },
      ]}
      selectedTrade={{ ...terminalTrade, exit_reason: "signal" }}
    />,
  );
  await waitFor(() =>
    expect(setMarkers).toHaveBeenLastCalledWith([
      expect.objectContaining({
        time: Date.parse(finalCandle.open_time) / 1000,
      }),
      expect.objectContaining({
        time: Date.parse(terminalTrade.exit_time) / 1000,
      }),
    ]),
  );
});

it("does not place a terminal exit on a nonmatching candle", async () => {
  render(
    <ExperimentChart
      candles={[{ ...finalCandle, open_time: "2026-03-31T23:50:00Z" }]}
      selectedTrade={terminalTrade}
    />,
  );
  await waitFor(() => expect(setMarkers).toHaveBeenLastCalledWith([]));
});
