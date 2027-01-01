import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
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
                {
                  symbol: "ETHUSDT",
                  timeframe: "5m",
                  open_time: "2026-12-19T02:05:00Z",
                  open: 1,
                  high: 2,
                  low: 1,
                  close: 2,
                  volume: 1,
                  is_final: true,
                },
                {
                  symbol: "BTCUSDT",
                  timeframe: "15m",
                  open_time: "2026-12-19T02:15:00Z",
                  open: 1,
                  high: 2,
                  low: 1,
                  close: 2,
                  volume: 1,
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

  it("runs a built-in strategy in place without saving to the database", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
        const url = new URL(String(input), "http://localhost");
        if (url.pathname === "/api/strategies") {
          return Promise.resolve(
            jsonResponse({
              strategies: [
                {
                  id: "moving_average",
                  parameter_schema: {
                    properties: {
                      fast_window: { type: "integer", minimum: 1 },
                      slow_window: { type: "integer", minimum: 2 },
                    },
                  },
                },
              ],
            }),
          );
        }
        if (
          url.pathname === "/api/strategy-definitions" &&
          (!init?.method || init.method === "GET")
        ) {
          return Promise.resolve(jsonResponse({ definitions: [] }));
        }
        if (url.pathname === "/api/experiments" && init?.method === "POST") {
          return Promise.resolve(
            jsonResponse({
              id: null,
              dataset_hash: "hash-builtin",
              metrics: {
                total_return: 0.08,
                net_pnl: 800,
                win_rate: 0.55,
                max_drawdown: -0.03,
                trade_count: 1,
                profit_factor: 1.5,
                sharpe_ratio: 1.1,
              },
              trades: [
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
              ],
            }),
          );
        }
        if (url.pathname === "/api/candles") {
          return Promise.resolve(jsonResponse([]));
        }
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      });
    vi.stubGlobal("fetch", fetchMock);

    render(<Backtest />);
    const fastInput = await screen.findByLabelText("fast_window");
    fireEvent.change(fastInput, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Run backtest" }));

    await screen.findByText("8.0%");
    expect(screen.getByText("$800.00")).toBeInTheDocument();
    expect(screen.getByText("hash-builtin")).toBeInTheDocument();
    expect(screen.getByText("Not saved")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Select trade 1" }),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(
      "/api/strategy-definitions",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/experiments",
      expect.objectContaining({
        method: "POST",
        body: expect.stringContaining('"persist":false'),
      }),
    );
  });

  it("runs a batch search and inspects a ranked result chart in place", async () => {
    const multiDefinitions = {
      definitions: [
        ...definitionsPayload.definitions,
        {
          strategy_id: "55555555-5555-4555-8555-555555555555",
          version: 1,
          strategy_type: "rsi",
          name: "RSI 14",
          parameters: { period: 14, oversold: 30, overbought: 70 },
        },
      ],
    };

    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
          const url = new URL(String(input), "http://localhost");
          if (url.pathname === "/api/strategies") {
            return Promise.resolve(jsonResponse({ strategies: [] }));
          }
          if (url.pathname === "/api/strategy-definitions") {
            return Promise.resolve(jsonResponse(multiDefinitions));
          }
          if (url.pathname === "/api/search-runs" && init?.method === "POST") {
            return Promise.resolve(
              jsonResponse({
                id: "66666666-6666-4666-8666-666666666666",
                state: "running",
                stop_reason: "max_candidates",
                tested: 2,
                current_candidate: 3,
                failure_count: 0,
              }),
            );
          }
          if (url.pathname.endsWith("/pause")) {
            return Promise.resolve(
              jsonResponse({
                id: "66666666-6666-4666-8666-666666666666",
                state: "paused",
                tested: 2,
                current_candidate: null,
                failure_count: 0,
                stop_reason: null,
              }),
            );
          }
          if (url.pathname.endsWith("/resume")) {
            return Promise.resolve(
              jsonResponse({
                id: "66666666-6666-4666-8666-666666666666",
                state: "running",
                tested: 2,
                current_candidate: 3,
                failure_count: 0,
                stop_reason: null,
              }),
            );
          }
          if (url.pathname === "/api/leaderboard") {
            return Promise.resolve(
              jsonResponse([
                {
                  rank: 1,
                  experiment_id: "77777777-7777-4777-8777-777777777777",
                  symbol: "BTCUSDT",
                  timeframe: "5m",
                  dataset_start: "2026-12-24T00:00:00.000Z",
                  dataset_end: "2026-12-24T23:55:00.000Z",
                  dataset_hash: "hash-search-1",
                  strategy_definition_id:
                    "11111111-1111-4111-8111-111111111111",
                  strategy_version: 1,
                  parameters: { fast_window: 9, slow_window: 21 },
                  score: 88.5,
                  metrics: {
                    total_return: 0.15,
                    net_pnl: 1500,
                    win_rate: 0.65,
                    max_drawdown: -0.04,
                    trade_count: 4,
                    profit_factor: 2.1,
                    sharpe_ratio: 1.8,
                  },
                },
              ]),
            );
          }
          if (
            url.pathname ===
            "/api/experiments/77777777-7777-4777-8777-777777777777/trades"
          ) {
            return Promise.resolve(jsonResponse([]));
          }
          if (url.pathname === "/api/candles") {
            return Promise.resolve(jsonResponse([]));
          }
          return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
        }),
    );

    render(<Backtest />);
    await screen.findByText(/MA 9\/21/i);

    fireEvent.click(screen.getByRole("tab", { name: "Batch search" }));
    fireEvent.click(screen.getByLabelText(/MA 9\/21/i));
    fireEvent.click(screen.getByLabelText(/RSI 14/i));
    fireEvent.click(screen.getByRole("button", { name: "Run search" }));

    await screen.findByText("66666666-6666-4666-8666-666666666666");
    expect(screen.getByText("running")).toBeInTheDocument();
    expect(screen.getByText("2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await screen.findByRole("button", { name: "Resume" });
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    await screen.findByRole("button", { name: "Pause" });
    fireEvent.click(
      await screen.findByRole("button", { name: "Inspect chart" }),
    );
    await screen.findByText("$1,500.00");
    expect(screen.getAllByText("15.0%")).toHaveLength(2);
    expect(screen.getByText("hash-search-1")).toBeInTheDocument();
  });

  it("discards a streamed poll body after pause has disposed its effect", async () => {
    let finishPoll!: () => void;
    const pollBody = new ReadableStream({
      start(controller) {
        finishPoll = () => {
          controller.enqueue(
            new TextEncoder().encode(
              JSON.stringify({
                id: "run-1",
                state: "running",
                tested: 0,
                current_candidate: 1,
                failure_count: 0,
                stop_reason: null,
              }),
            ),
          );
          controller.close();
        };
      },
    });
    const fetchMock = vi
      .fn()
      .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input), "http://localhost").pathname;
        if (path === "/api/strategies")
          return Promise.resolve(jsonResponse({ strategies: [] }));
        if (path === "/api/strategy-definitions") {
          return Promise.resolve(
            jsonResponse({
              definitions: [
                ...definitionsPayload.definitions,
                {
                  ...definitionsPayload.definitions[0],
                  strategy_id: "55555555-5555-4555-8555-555555555555",
                  name: "RSI 14",
                },
              ],
            }),
          );
        }
        if (path === "/api/search-runs" && init?.method === "POST") {
          return Promise.resolve(
            jsonResponse({
              id: "run-1",
              state: "running",
              tested: 0,
              current_candidate: 1,
              failure_count: 0,
              stop_reason: null,
            }),
          );
        }
        if (
          path === "/api/search-runs/run-1" &&
          (!init?.method || init.method === "GET")
        ) {
          return Promise.resolve(new Response(pollBody));
        }
        if (path === "/api/search-runs/run-1/pause") {
          return Promise.resolve(
            jsonResponse({
              id: "run-1",
              state: "paused",
              tested: 1,
              current_candidate: null,
              failure_count: 0,
              stop_reason: null,
            }),
          );
        }
        if (path === "/api/leaderboard")
          return Promise.resolve(jsonResponse([]));
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<Backtest />);
    await screen.findByText(/MA 9\/21/i);
    fireEvent.click(screen.getByRole("tab", { name: "Batch search" }));
    fireEvent.click(screen.getByLabelText(/MA 9\/21/i));
    fireEvent.click(screen.getByLabelText(/RSI 14/i));
    fireEvent.click(screen.getByRole("button", { name: "Run search" }));
    await screen.findByText("run-1");
    await waitFor(
      () =>
        expect(fetchMock).toHaveBeenCalledWith(
          "/api/search-runs/run-1",
          expect.anything(),
        ),
      { timeout: 2500 },
    );
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await screen.findByRole("button", { name: "Resume" });
    await waitFor(() => {
      const pollCalls = fetchMock.mock.calls.filter(
        ([input]) => String(input) === "/api/search-runs/run-1",
      );
      expect(pollCalls.length).toBeGreaterThan(0);
      for (const [, init] of pollCalls) {
        expect(init?.signal?.aborted).toBe(true);
      }
    });
    await act(async () => {
      finishPoll();
    });
    expect(screen.getByRole("button", { name: "Resume" })).toBeInTheDocument();
    expect(screen.getByText("paused")).toBeInTheDocument();
  });

  it("edits a saved definition in the existing form and cancels back to the create draft", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const path = new URL(String(input), "http://localhost").pathname;
        if (path === "/api/strategies")
          return Promise.resolve(
            jsonResponse({
              strategies: [
                {
                  id: "moving_average",
                  parameter_schema: {
                    properties: {
                      fast_window: { type: "integer", minimum: 1 },
                      slow_window: { type: "integer", minimum: 2 },
                    },
                  },
                },
              ],
            }),
          );
        if (path === "/api/strategy-definitions")
          return Promise.resolve(jsonResponse(definitionsPayload));
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      }),
    );
    render(<Backtest />);
    const name = (await screen.findByLabelText(
      "Definition name",
    )) as HTMLInputElement;
    fireEvent.change(name, { target: { value: "Unfinished draft" } });
    fireEvent.change(screen.getByLabelText("fast_window"), {
      target: { value: "6" },
    });
    fireEvent.click(screen.getByRole("tab", { name: "Saved definition" }));
    const edit = screen.getByRole("button", { name: "Edit MA 9/21 v1" });
    edit.focus();
    fireEvent.click(edit);
    expect(screen.getByLabelText("Strategy type")).toBeDisabled();
    expect(screen.getByLabelText("Definition name")).toHaveValue("MA 9/21");
    expect(screen.getByLabelText("fast_window")).toHaveValue(9);
    fireEvent.click(screen.getByRole("button", { name: "Cancel edit" }));
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Edit MA 9/21 v1" }),
      ).toHaveFocus(),
    );
    fireEvent.click(screen.getByRole("tab", { name: "Built-in strategy" }));
    expect(screen.getByLabelText("Definition name")).toHaveValue(
      "Unfinished draft",
    );
    expect(screen.getByLabelText("fast_window")).toHaveValue(6);
    expect(
      screen.queryByRole("button", { name: "Save new version" }),
    ).toBeNull();
  });

  it("appends a new version while the selected old version remains available for replay", async () => {
    const created = {
      ...definitionsPayload.definitions[0],
      version: 2,
      name: "MA revision",
      parameters: { fast_window: 5, slow_window: 21 },
    };
    const fetchMock = vi
      .fn()
      .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
        const path = new URL(String(input), "http://localhost").pathname;
        if (path === "/api/strategies")
          return Promise.resolve(
            jsonResponse({
              strategies: [
                {
                  id: "moving_average",
                  parameter_schema: {
                    properties: {
                      fast_window: { type: "integer", minimum: 1 },
                      slow_window: { type: "integer", minimum: 2 },
                    },
                  },
                },
              ],
            }),
          );
        if (path === "/api/strategy-definitions" && init?.method === "POST") {
          return Promise.resolve(jsonResponse(created));
        }
        if (path === "/api/strategy-definitions")
          return Promise.resolve(
            jsonResponse({
              definitions: [
                { ...definitionsPayload.definitions[0], category: "research" },
              ],
            }),
          );
        if (path === "/api/experiments" && init?.method === "POST") {
          return Promise.resolve(
            jsonResponse({
              id: "replay-1",
              dataset_hash: "hash-v1",
              metrics: {
                total_return: null,
                net_pnl: null,
                win_rate: null,
                max_drawdown: null,
                trade_count: 0,
                profit_factor: null,
                sharpe_ratio: null,
              },
            }),
          );
        }
        if (path === "/api/candles" || path.endsWith("/trades"))
          return Promise.resolve(jsonResponse([]));
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<Backtest />);
    await screen.findByLabelText("Definition name");
    fireEvent.click(screen.getByRole("tab", { name: "Saved definition" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit MA 9/21 v1" }));
    fireEvent.change(screen.getByLabelText("Definition name"), {
      target: { value: "MA revision" },
    });
    fireEvent.change(screen.getByLabelText("fast_window"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save new version" }));
    await screen.findByRole("button", { name: "Edit MA 9/21 v1" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/strategy-definitions",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          strategy_type: "moving_average",
          name: "MA revision",
          parameters: { fast_window: 5, slow_window: 21 },
          strategy_id: definitionsPayload.definitions[0].strategy_id,
          category: "research",
        }),
      }),
    );
    const trigger = screen.getByRole("button", { name: "Strategy definition" });
    expect(trigger).toHaveTextContent("MA 9/21");
    fireEvent.click(trigger);
    expect(
      screen.getByRole("option", { name: /MA revision/ }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("option", { name: /MA 9\/21/ }));
    fireEvent.click(screen.getByRole("button", { name: "Run backtest" }));
    await screen.findByText("hash-v1");
    const post = fetchMock.mock.calls.find(
      ([path, init]) => path === "/api/experiments" && init?.method === "POST",
    );
    expect(JSON.parse(post![1].body)).toMatchObject({
      strategy_definition_id: definitionsPayload.definitions[0].strategy_id,
      strategy_version: 1,
    });
  });

  it("opens the bounded strategy definition dropdown and selects an option", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = new URL(String(input), "http://localhost");
        if (url.pathname === "/api/strategy-definitions") {
          return Promise.resolve(
            jsonResponse({
              definitions: [
                ...definitionsPayload.definitions,
                {
                  strategy_id: "88888888-8888-4888-8888-888888888888",
                  version: 1,
                  strategy_type: "rsi",
                  name: "RSI 14",
                  parameters: { period: 14 },
                },
              ],
            }),
          );
        }
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      }),
    );

    render(<Backtest />);
    const trigger = await screen.findByRole("button", {
      name: /Strategy definition/i,
    });
    await waitFor(() => expect(trigger).toBeEnabled());
    fireEvent.click(trigger);

    const listbox = screen.getByRole("listbox", {
      name: "Strategy definitions",
    });
    expect(listbox).toBeInTheDocument();

    fireEvent.click(screen.getByRole("option", { name: /RSI 14/i }));
    expect(
      screen.queryByRole("listbox", { name: "Strategy definitions" }),
    ).toBeNull();
    expect(trigger).toHaveTextContent(/RSI 14/i);
  });

  it("formats composite children parameters without [object Object]", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = new URL(String(input), "http://localhost");
        if (url.pathname === "/api/strategy-definitions") {
          return Promise.resolve(
            jsonResponse({
              definitions: [
                {
                  strategy_id: "99999999-9999-4999-8999-999999999999",
                  version: 1,
                  strategy_type: "composite",
                  name: "Combo",
                  parameters: {
                    children: [
                      {
                        strategy_type: "moving_average",
                        parameters: { fast_window: 9, slow_window: 21 },
                      },
                      { strategy_type: "rsi" },
                    ],
                  },
                },
              ],
            }),
          );
        }
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      }),
    );

    render(<Backtest />);
    const trigger = await screen.findByRole("button", {
      name: /Strategy definition/i,
    });
    expect(trigger).toHaveTextContent(/Moving Average Crossover/);
    expect(trigger).toHaveTextContent(/RSI Momentum/);
    expect(trigger.textContent).not.toContain("[object Object]");
  });

  it("defaults date range to today and shows an applied sign for Use yesterday (UTC)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = new URL(String(input), "http://localhost");
        if (url.pathname === "/api/strategy-definitions") {
          return Promise.resolve(jsonResponse({ definitions: [] }));
        }
        return Promise.resolve(jsonResponse({ detail: "not found" }, 404));
      }),
    );

    const today = new Date().toISOString().slice(0, 10);
    const yesterdayDate = new Date();
    yesterdayDate.setUTCDate(yesterdayDate.getUTCDate() - 1);
    const yesterday = yesterdayDate.toISOString().slice(0, 10);

    render(<Backtest />);
    const fromInput = screen.getByLabelText("From") as HTMLInputElement;
    const toInput = screen.getByLabelText("To") as HTMLInputElement;
    expect(fromInput.value).toBe(today);
    expect(toInput.value).toBe(today);

    const yesterdayButton = screen.getByRole("button", {
      name: "Use yesterday (UTC)",
    });
    expect(yesterdayButton).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(yesterdayButton);
    expect(fromInput.value).toBe(yesterday);
    expect(toInput.value).toBe(yesterday);
    expect(
      screen.getByRole("button", { name: "Yesterday (UTC) applied ✓" }),
    ).toHaveAttribute("aria-pressed", "true");

    fireEvent.change(fromInput, { target: { value: today } });
    expect(
      screen.getByRole("button", { name: "Use yesterday (UTC)" }),
    ).toHaveAttribute("aria-pressed", "false");
  });
});
