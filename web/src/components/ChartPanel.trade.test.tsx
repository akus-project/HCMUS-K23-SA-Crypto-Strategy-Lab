import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ChartPanel } from "./ChartPanel";
import type { Candle, SelectedTrade } from "../market/marketData";

const { setMarkers, applyTimeOptions } = vi.hoisted(() => ({
  setMarkers: vi.fn(),
  applyTimeOptions: vi.fn(),
}));
vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  HistogramSeries: {},
  LineSeries: {},
  createSeriesMarkers: () => ({ setMarkers, detach: vi.fn() }),
  createChart: () => ({
    addSeries: () => {
      let lastTime = -Infinity;
      return {
        applyOptions: vi.fn(),
        setData: vi.fn((rows: { time: number }[]) => {
          lastTime = rows.at(-1)?.time ?? -Infinity;
        }),
        update: vi.fn((row: { time: number }) => {
          if (row.time < lastTime)
            throw new Error("Cannot update an older chart bar");
          lastTime = row.time;
        }),
      };
    },
    priceScale: () => ({ applyOptions: vi.fn() }),
    timeScale: () => ({
      applyOptions: applyTimeOptions,
      fitContent: vi.fn(),
    }),
    remove: vi.fn(),
  }),
}));

const selection: SelectedTrade = {
  experimentId: "stored-experiment",
  symbol: "BTCUSDT",
  timeframe: "5m",
  trade: {
    side: "long",
    entry_time: "2026-03-31T22:30:00Z",
    entry_price: 47050.4,
    exit_time: "2026-03-31T23:40:00Z",
    exit_price: 47300.2,
    quantity: 1,
    pnl: 249.8,
    fees: 0,
    exit_reason: "reversal",
  },
};
const candle = (open_time: string): Candle => ({
  symbol: "BTCUSDT",
  timeframe: "5m",
  open_time,
  open: 47000,
  high: 47400,
  low: 46900,
  close: 47100,
  volume: 10,
  is_final: true,
});
const history = [
  candle("2026-03-31T22:30:00Z"),
  candle("2026-03-31T23:40:00Z"),
  candle("2026-03-31T23:55:00Z"),
];
const defaults = {
  chart: { id: 1, symbol: "BTCUSDT" as const, timeframe: "5m" as const },
  connected: false,
  liveCandle: null,
  historyRefreshKey: 0,
  onSymbolChange: vi.fn(),
  onTimeframeChange: vi.fn(),
  onClearTrade: vi.fn(),
};

beforeEach(() => {
  setMarkers.mockClear();
  applyTimeOptions.mockClear();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(JSON.stringify(history))),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("ignores history that finishes after its chart context was replaced", async () => {
  let finishOldHistory!: (response: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(
    () => new Promise((resolve) => (finishOldHistory = resolve)),
  );
  const { rerender } = render(<ChartPanel {...defaults} />);
  vi.mocked(fetch).mockResolvedValueOnce(
    new Response(
      JSON.stringify(history.map((row) => ({ ...row, symbol: "ETHUSDT" }))),
    ),
  );
  rerender(
    <ChartPanel
      {...defaults}
      chart={{ ...defaults.chart, symbol: "ETHUSDT" }}
    />,
  );
  await screen.findByText("47,100");

  await act(async () => {
    finishOldHistory(new Response(JSON.stringify(history)));
  });

  expect(screen.getByText("47,100")).toBeInTheDocument();
  expect(screen.queryByText("No market data")).not.toBeInTheDocument();
});

it("keeps a live volume gap visible after the next candle and retains the newest close", async () => {
  const { rerender } = render(<ChartPanel {...defaults} />);
  await screen.findByText("47,100");
  const missingVolume = { ...candle("2026-04-01T00:00:00Z"), volume: null };
  rerender(<ChartPanel {...defaults} liveCandle={missingVolume} />);
  await screen.findByText("Volume gap");

  const next = { ...candle("2026-04-01T00:05:00Z"), close: 47200 };
  rerender(<ChartPanel {...defaults} liveCandle={next} />);
  await screen.findByText("47,200");
  expect(screen.getByText("Volume gap")).toBeInTheDocument();

  rerender(<ChartPanel {...defaults} liveCandle={missingVolume} />);
  expect(screen.getByText("47,200")).toBeInTheDocument();
});

it("replaces a single-candle snapshot when refreshed history ends earlier", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(
    new Response(JSON.stringify([history[2]])),
  );
  const view = render(<ChartPanel {...defaults} />);
  await screen.findByText("47,100");
  vi.mocked(fetch).mockResolvedValueOnce(
    new Response(JSON.stringify([{ ...history[0], close: 47200 }])),
  );
  view.rerender(<ChartPanel {...defaults} historyRefreshKey={1} />);
  expect(await screen.findByText("47,200")).toBeVisible();
});

it("places entry and exit at exact loaded candle times and execution prices", async () => {
  render(<ChartPanel {...defaults} selectedTrade={selection} />);
  await waitFor(() =>
    expect(setMarkers).toHaveBeenLastCalledWith([
      expect.objectContaining({
        time: Date.parse("2026-03-31T22:30:00Z") / 1000,
        position: "belowBar",
        shape: "arrowUp",
        text: "Entry · 22:30 UTC · 47,050.4",
      }),
      expect.objectContaining({
        time: Date.parse("2026-03-31T23:40:00Z") / 1000,
        position: "aboveBar",
        shape: "arrowDown",
        text: "Exit · 23:40 UTC · 47,300.2",
      }),
    ]),
  );
  fireEvent.click(screen.getByRole("button", { name: "Clear selected trade" }));
  expect(defaults.onClearTrade).toHaveBeenCalled();
});

it("withholds markers and names missing history rather than placing a nearest candle", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(
    new Response(JSON.stringify([candle("2026-03-31T23:55:00Z")])),
  );
  render(<ChartPanel {...defaults} selectedTrade={selection} />);
  const warning = await screen.findByText(
    /entry and exit outside loaded history/i,
  );
  expect(warning).toBeVisible();
  expect(warning.closest(".chart-foot")).toBeNull();
  expect(setMarkers).toHaveBeenLastCalledWith([]);
});

it("withholds markers for a mismatched symbol or timeframe", async () => {
  const { rerender } = render(
    <ChartPanel
      {...defaults}
      chart={{ id: 1, symbol: "BTCUSDT", timeframe: "15m" }}
      selectedTrade={selection}
    />,
  );
  await waitFor(() => expect(setMarkers).toHaveBeenLastCalledWith([]));
  expect(
    screen.queryByRole("button", { name: "Clear selected trade" }),
  ).toBeNull();
  rerender(
    <ChartPanel
      {...defaults}
      chart={{ id: 1, symbol: "ETHUSDT", timeframe: "5m" }}
      selectedTrade={selection}
    />,
  );
  await waitFor(() => expect(setMarkers).toHaveBeenLastCalledWith([]));
  expect(
    screen.queryByRole("button", { name: "Clear selected trade" }),
  ).toBeNull();
});

it("maps final-close exits only to the immediately preceding loaded candle", async () => {
  render(
    <ChartPanel
      {...defaults}
      selectedTrade={{
        ...selection,
        trade: {
          ...selection.trade,
          exit_time: "2026-04-01T00:00:00Z",
          exit_reason: "end_of_data",
        },
      }}
    />,
  );
  await waitFor(() =>
    expect(setMarkers).toHaveBeenLastCalledWith([
      expect.objectContaining({
        time: Date.parse("2026-03-31T22:30:00Z") / 1000,
      }),
      expect.objectContaining({
        time: Date.parse("2026-03-31T23:55:00Z") / 1000,
      }),
    ]),
  );
});

it("removes markers if refreshed history fails", async () => {
  const { rerender } = render(
    <ChartPanel {...defaults} selectedTrade={selection} />,
  );
  await waitFor(() =>
    expect(setMarkers).toHaveBeenLastCalledWith(
      expect.arrayContaining([
        expect.objectContaining({ text: expect.stringContaining("Exit") }),
      ]),
    ),
  );
  vi.mocked(fetch).mockResolvedValueOnce(
    new Response(JSON.stringify({ detail: "history unavailable" }), {
      status: 503,
    }),
  );
  rerender(
    <ChartPanel
      {...defaults}
      historyRefreshKey={1}
      selectedTrade={selection}
    />,
  );
  await screen.findByText(/History unavailable · history unavailable/i);
  expect(setMarkers).toHaveBeenLastCalledWith([]);
});

it("reserves chart-edge space only while the selected trade has markers", async () => {
  const { rerender } = render(
    <ChartPanel {...defaults} selectedTrade={selection} />,
  );
  await waitFor(() =>
    expect(applyTimeOptions).toHaveBeenLastCalledWith({
      rightOffsetPixels: 72,
    }),
  );
  rerender(<ChartPanel {...defaults} />);
  expect(applyTimeOptions).toHaveBeenLastCalledWith({ rightOffsetPixels: 0 });
});
