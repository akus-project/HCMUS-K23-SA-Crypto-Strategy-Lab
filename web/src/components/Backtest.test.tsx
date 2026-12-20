import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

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

import { Backtest } from "./Backtest";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

describe("Backtest workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  const definitionsPayload = {
    definitions: [
      {
        strategy_id: "11111111-1111-4111-8111-111111111111",
        version: 1,
        strategy_type: "moving_average",
        name: "MA 9/21",
        parameters: { fast_window: 9, slow_window: 21 },
      },
    ],
  };

  it("loads definitions, runs a backtest, renders metrics, chart candles, and selects trades in place", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
          const url = new URL(String(input), "http://localhost");
          if (url.pathname === "/api/strategy-definitions") {
            return Promise.resolve(jsonResponse(definitionsPayload));
          }
          if (url.pathname === "/api/experiments" && init?.method === "POST") {
            return Promise.resolve(
              jsonResponse({
                id: "22222222-2222-4222-8222-222222222222",
                dataset_hash: "hash-abc123",
                metrics: {
                  total_return: 0.125,
                  net_pnl: 1250,
                  win_rate: 0.6,
                  max_drawdown: -0.045,
                  trade_count: 5,
                  profit_factor: 1.75,
                  sharpe_ratio: 1.32,
                },
              }),
            );
          }
          if (
            url.pathname ===
            "/api/experiments/22222222-2222-4222-8222-222222222222/trades"
          ) {
            return Promise.resolve(
              jsonResponse([
                {
                  side: "long",
                  entry_time: "2026-12-19T01:00:00Z",
                  entry_price: 95000,
                  exit_time: "2026-12-19T02:00:00Z",
                  exit_price: 96000,
                  quantity: 0.1,
                  pnl: 100,
                  fees: 2,
                  exit_reason: "signal",
                },
              ]),
            );
          }
          if (url.pathname === "/api/candles") {
            return Promise.resolve(
              jsonResponse([
                {
                  symbol: "BTCUSDT",
                  timeframe: "5m",
                  open_time: "2026-12-19T01:00:00Z",
                  open: 95000,
                  high: 95500,
                  low: 94800,
                  close: 95400,
                  volume: 10,
                  is_final: true,
                },
                {
                  symbol: "BTCUSDT",
                  timeframe: "5m",
                  open_time: "2026-12-19T02:00:00Z",
                  open: 95400,
                  high: 96200,
                  low: 95300,
                  close: 96000,
                  volume: 12,
                  is_final: true,
                },
              ]),
            );
          }
          return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
        }),
    );

    render(<Backtest />);
    await screen.findByText(/MA 9\/21/i);

    fireEvent.click(screen.getByRole("button", { name: "Run backtest" }));

    await screen.findByText("12.5%");
    expect(screen.getByText("$1,250.00")).toBeInTheDocument();
    expect(screen.getByText(/Profit factor 1\.75/)).toBeInTheDocument();
    expect(screen.getByText("hash-abc123")).toBeInTheDocument();
    await screen.findByText("2 candles");

    const selectTrade = await screen.findByRole("button", {
      name: "Select trade 1",
    });
    expect(selectTrade).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/LONG · Entry 95000\.00/)).toBeInTheDocument();
  });

  it("displays an error alert when the backtest request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
          const url = new URL(String(input), "http://localhost");
          if (url.pathname === "/api/strategy-definitions") {
            return Promise.resolve(jsonResponse(definitionsPayload));
          }
          if (url.pathname === "/api/experiments" && init?.method === "POST") {
            return Promise.resolve(
              jsonResponse(
                { detail: "missing candle in requested range" },
                400,
              ),
            );
          }
          return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
        }),
    );

    render(<Backtest />);
    await screen.findByText(/MA 9\/21/i);
    fireEvent.click(screen.getByRole("button", { name: "Run backtest" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "missing candle in requested range",
    );
  });
});
