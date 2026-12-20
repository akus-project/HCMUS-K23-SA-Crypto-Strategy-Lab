import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { Backtest } from "./Backtest";

vi.mock("./BacktestChart", () => ({
  BacktestChart: () => <div data-testid="backtest-chart" />,
}));

const metrics = {
  total_return: 0.5534209149,
  net_pnl: 553.4209149,
  win_rate: 0.6476472246,
  max_drawdown: 0.1550637362,
  trade_count: 2,
  profit_factor: 1.0680188185,
  sharpe_ratio: 3.5103017353,
};
const entry = {
  experiment_id: "experiment-1",
  symbol: "BTCUSDT",
  timeframe: "5m",
  dataset_start: "2026-01-01T00:00:00.000Z",
  dataset_end: "2026-03-31T23:55:00.000Z",
  strategy_definition_id: "strategy-1",
  strategy_version: 1,
  parameters: { period: 2 },
  metrics,
};
const details = {
  id: entry.experiment_id,
  inputs: {
    symbol: entry.symbol,
    timeframe: entry.timeframe,
    dataset_start: entry.dataset_start,
    dataset_end: entry.dataset_end,
    dataset_hash: "dataset-hash",
    strategy_definition_id: entry.strategy_definition_id,
    strategy_version: entry.strategy_version,
    parameters: entry.parameters,
    initial_equity: 1000,
    fees_bps: 0,
    slippage_bps: 0,
    seed: 7,
  },
  metrics,
};
const trades = [
  {
    side: "long",
    entry_time: "2026-03-31T23:50:00.000Z",
    entry_price: 100,
    exit_time: "2026-03-31T23:55:00.000Z",
    exit_price: 110,
    quantity: 10,
    pnl: 100,
    fees: 0,
    exit_reason: "end_of_data",
  },
  {
    side: "short",
    entry_time: "2026-03-31T23:45:00.000Z",
    entry_price: 120,
    exit_time: "2026-03-31T23:50:00.000Z",
    exit_price: 110,
    quantity: 5,
    pnl: 50,
    fees: 0,
    exit_reason: "reversal",
  },
];
const candles = [
  {
    symbol: "BTCUSDT",
    timeframe: "5m",
    open_time: "2026-03-31T23:50:00.000Z",
    open: 100,
    high: 112,
    low: 99,
    close: 110,
    volume: 10,
    is_final: true,
  },
  {
    symbol: "BTCUSDT",
    timeframe: "5m",
    open_time: "2026-03-31T23:55:00.000Z",
    open: 110,
    high: 115,
    low: 109,
    close: 112,
    volume: 12,
    is_final: true,
  },
];

function json(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/api/leaderboard"))
        return Promise.resolve(json([entry]));
      if (url === "/api/experiments" && init?.method === "POST")
        return Promise.resolve(
          json({ id: "experiment-2", metrics, dataset_hash: "dataset-hash" }),
        );
      if (url.startsWith("/api/experiments/") && url.endsWith("/trades"))
        return Promise.resolve(json(trades));
      if (url.startsWith("/api/experiments/"))
        return Promise.resolve(json({ ...details, id: url.split("/").pop() }));
      if (url.startsWith("/api/candles")) return Promise.resolve(json(candles));
      return Promise.resolve(
        json({ detail: `Unexpected request: ${url}` }, 500),
      );
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

it("loads real stored metrics, candles, and selectable trades", async () => {
  render(<Backtest />);

  expect(await screen.findByText("55.3%")).toBeVisible();
  expect(screen.getByText("$553.42")).toBeVisible();
  expect(screen.getByText("64.8%")).toBeVisible();
  expect(screen.getByText("15.5%")).toBeVisible();
  expect(screen.getByText("3.51")).toBeVisible();
  expect(screen.getByTestId("backtest-chart")).toBeVisible();
  expect(screen.getByText(/2 · Profit factor/)).toBeVisible();

  fireEvent.click(screen.getByRole("button", { name: "Select trade 2" }));
  expect(
    screen.getByRole("button", { name: "Select trade 2" }),
  ).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText("Entry", { selector: "span" })).toHaveTextContent(
    "120",
  );
  expect(
    vi
      .mocked(fetch)
      .mock.calls.some(([input]) => String(input).startsWith("/api/candles?")),
  ).toBe(true);
});

it("runs the selected strategy with edited capital and costs", async () => {
  render(<Backtest />);
  const run = await screen.findByRole("button", { name: "Run backtest" });
  await waitFor(() => expect(run).toBeEnabled());

  fireEvent.change(screen.getByLabelText("Backtest capital"), {
    target: { value: "2000" },
  });
  fireEvent.change(screen.getByLabelText("Backtest fees"), {
    target: { value: "10" },
  });
  fireEvent.change(screen.getByLabelText("Backtest slippage"), {
    target: { value: "5" },
  });
  fireEvent.click(run);

  await waitFor(() => {
    const post = vi
      .mocked(fetch)
      .mock.calls.find(([, init]) => init?.method === "POST");
    expect(post).toBeDefined();
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
      symbol: "BTCUSDT",
      timeframe: "5m",
      start: "2026-01-01T00:00:00.000Z",
      end: "2026-03-31T23:55:00.000Z",
      strategy_definition_id: "strategy-1",
      strategy_version: 1,
      initial_equity: 2000,
      fees_bps: 10,
      slippage_bps: 5,
      seed: 7,
    });
  });
});

it("rejects an invalid date range without requesting a leaderboard", async () => {
  render(<Backtest />);
  await screen.findByText("55.3%");
  vi.mocked(fetch).mockClear();
  fireEvent.change(screen.getByLabelText("Backtest start date"), {
    target: { value: "2026-04-01" },
  });

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Choose a valid start and end date.",
  );
  expect(
    vi
      .mocked(fetch)
      .mock.calls.some(([input]) =>
        String(input).startsWith("/api/leaderboard"),
      ),
  ).toBe(false);
});
