import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { setData } = vi.hoisted(() => ({ setData: vi.fn() }));

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  createSeriesMarkers: () => ({ setMarkers: vi.fn(), detach: vi.fn() }),
  createChart: () => ({
    addSeries: () => ({ setData }),
    timeScale: () => ({ fitContent: vi.fn() }),
    applyOptions: vi.fn(),
    remove: vi.fn(),
  }),
}));

import { Discovery } from "./Discovery";

const fixtureEntries = [
  {
    rank: 1,
    experiment_id: "11111111-1111-4111-8111-111111111142",
    symbol: "BTCUSDT",
    timeframe: "5m",
    dataset_start: "2026-01-01T00:00:00Z",
    dataset_end: "2026-03-31T23:55:00Z",
    dataset_hash: "fixture-dataset-9f2ca71e",
    strategy_definition_id: "fixture-strategy-ma-rsi",
    strategy_version: 3,
    parameters: { fast_window: 20, slow_window: 50, rsi_period: 14 },
    completed_at: "2026-04-01T12:04:00Z",
    score: 92.4,
    metrics: {
      total_return: 0.242,
      net_pnl: 2420,
      win_rate: 0.583,
      max_drawdown: -0.084,
      trade_count: 36,
      profit_factor: 1.87,
      sharpe_ratio: 1.42,
    },
  },
  {
    rank: 2,
    experiment_id: "11111111-1111-4111-8111-111111111141",
    symbol: "BTCUSDT",
    timeframe: "5m",
    dataset_start: "2026-01-01T00:00:00Z",
    dataset_end: "2026-03-31T23:55:00Z",
    dataset_hash: "fixture-dataset-a11ce123",
    strategy_definition_id: "fixture-strategy-ma-bb",
    strategy_version: 2,
    parameters: { fast_window: 12 },
    completed_at: "2026-04-01T12:02:00Z",
    score: 88.1,
    metrics: {
      total_return: 0.3,
      net_pnl: 2170,
      win_rate: 0.556,
      max_drawdown: -0.091,
      trade_count: 32,
      profit_factor: 1.64,
      sharpe_ratio: 1.21,
    },
  },
];

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: status === 200 ? { "X-Fixture-Source": "deterministic" } : {},
  });
}

describe("Discovery leaderboard", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation((input: RequestInfo | URL) => {
        const url = new URL(String(input), "http://localhost");
        if (url.pathname === "/api/leaderboard") {
          return Promise.resolve(response(fixtureEntries));
        }
        if (
          url.pathname ===
          "/api/experiments/11111111-1111-4111-8111-111111111142"
        ) {
          return Promise.resolve(
            response({
              id: "11111111-1111-4111-8111-111111111142",
              inputs: {
                symbol: "BTCUSDT",
                timeframe: "5m",
                dataset_start: "2026-01-01T00:00:00Z",
                dataset_end: "2026-03-31T23:55:00Z",
                dataset_hash: "fixture-dataset-9f2ca71e",
                strategy_definition_id: "fixture-strategy-ma-rsi",
                strategy_version: 3,
                parameters: {
                  fast_window: 20,
                  slow_window: 50,
                  rsi_period: 14,
                },
                initial_equity: 10_000,
                fees_bps: 10,
                slippage_bps: 5,
                seed: 42,
                engine_version: "1",
                code_revision: "fixture-revision",
              },
              metrics: fixtureEntries[0].metrics,
            }),
          );
        }
        if (url.pathname.endsWith("/trades")) {
          return Promise.resolve(
            response([
              {
                side: "long",
                entry_time: "2026-03-31T22:30:00Z",
                entry_price: 47050,
                exit_time: "2026-03-31T23:40:00Z",
                exit_price: 47300,
                quantity: 1,
                pnl: 250,
                fees: 0,
                exit_reason: "reversal",
              },
              {
                side: "short",
                entry_time: "2026-03-31T23:40:00Z",
                entry_price: 47300,
                exit_time: "2026-04-01T00:00:00Z",
                exit_price: 47200,
                quantity: 1,
                pnl: 100,
                fees: 0,
                exit_reason: "end_of_data",
              },
            ]),
          );
        }
        return Promise.resolve(response([], 404));
      }),
    );
  });

  afterEach(() => {
    window.history.replaceState(null, "", "#discovery/leaderboard");
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("keeps the selected experiment chart inside its symbol and timeframe", async () => {
    const original = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, init) => {
      if (
        new URL(String(input), "http://localhost").pathname === "/api/candles"
      ) {
        return Promise.resolve(
          response([
            {
              symbol: "ETHUSDT",
              timeframe: "5m",
              open_time: "2026-03-31T23:50:00Z",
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
              open_time: "2026-03-31T23:45:00Z",
              open: 1,
              high: 2,
              low: 1,
              close: 2,
              volume: 1,
              is_final: true,
            },
            {
              symbol: "BTCUSDT",
              timeframe: "5m",
              open_time: "2026-03-31T23:55:00Z",
              open: 100,
              high: 110,
              low: 90,
              close: 105,
              volume: 1,
              is_final: true,
            },
          ]),
        );
      }
      return original(input, init);
    });
    render(<Discovery />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );
    await waitFor(() =>
      expect(setData).toHaveBeenLastCalledWith([
        expect.objectContaining({
          time: Date.parse("2026-03-31T23:55:00Z") / 1000,
        }),
      ]),
    );
  });

  it("uses the last candle open of the inclusive end date", async () => {
    render(<Discovery />);

    const query = () =>
      new URL(String(vi.mocked(fetch).mock.lastCall?.[0]), "http://localhost")
        .searchParams;
    await waitFor(() => {
      expect(query().get("start")).toBe("2026-11-01T00:00:00.000Z");
      expect(query().get("end")).toBe("2026-12-31T23:55:00.000Z");
    });
    fireEvent.change(screen.getByRole("combobox", { name: "Timeframe" }), {
      target: { value: "4h" },
    });
    await waitFor(() => {
      expect(query().get("end")).toBe("2026-12-31T20:00:00.000Z");
    });
  });

  it("announces loading before showing a fixture-labeled empty state", async () => {
    let resolveRequest!: (value: Response) => void;
    vi.mocked(fetch).mockImplementationOnce(
      () => new Promise((resolve) => (resolveRequest = resolve)),
    );

    render(<Discovery />);

    expect(screen.getByRole("status")).toHaveTextContent(
      /loading leaderboard/i,
    );
    await act(async () => resolveRequest(response([])));

    expect(
      await screen.findByText(/no eligible experiments in this context/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/deterministic fixture/i)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /refresh leaderboard/i }),
    ).toBeEnabled();
  });

  it("shows a recoverable error when the leaderboard request fails", async () => {
    vi.mocked(fetch).mockImplementationOnce(() =>
      Promise.resolve(response({ detail: "leaderboard unavailable" }, 503)),
    );

    render(<Discovery />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /leaderboard unavailable/i,
    );
    expect(
      screen.getByRole("button", { name: /retry leaderboard/i }),
    ).toBeEnabled();
  });

  it("ignores a late leaderboard response after the context changes", async () => {
    let resolveStale!: (value: Response) => void;
    const firstSignal = { current: undefined as AbortSignal | undefined };
    vi.mocked(fetch)
      .mockImplementationOnce((_input, options) => {
        firstSignal.current = options?.signal ?? undefined;
        return new Promise((resolve) => (resolveStale = resolve));
      })
      .mockImplementationOnce(() => Promise.resolve(response([])));

    render(<Discovery />);
    fireEvent.change(screen.getByRole("combobox", { name: "Symbol" }), {
      target: { value: "ETHUSDT" },
    });

    expect(
      await screen.findByText(/no eligible experiments in this context/i),
    ).toBeInTheDocument();
    expect(firstSignal.current?.aborted).toBe(true);

    await act(async () => resolveStale(response(fixtureEntries)));

    expect(
      screen.getByText(/no eligible experiments in this context/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    ).toBeNull();
  });

  it("refreshes and sorts rows while preserving official ranks", async () => {
    render(<Discovery />);
    await screen.findByRole("row", { name: /fixture strategy ma rsi/i });

    const refresh = screen.getByRole("button", {
      name: /refresh leaderboard/i,
    });
    vi.mocked(fetch).mockImplementationOnce(() =>
      Promise.resolve(
        response([
          ...fixtureEntries,
          {
            ...fixtureEntries[1],
            rank: 3,
            experiment_id: "11111111-1111-4111-8111-111111111140",
          },
        ]),
      ),
    );
    await act(async () => fireEvent.click(refresh));
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111140/i,
      }),
    ).toBeInTheDocument();

    fireEvent.change(
      screen.getByRole("combobox", { name: /sort leaderboard/i }),
      {
        target: { value: "total_return" },
      },
    );
    const dataRows = screen.getAllByRole("row").slice(1);
    expect(dataRows[0]).toHaveAccessibleName(/fixture strategy ma bb/i);
    expect(dataRows[0]).toHaveTextContent("2");
    expect(dataRows[1]).toHaveAccessibleName(/fixture strategy ma bb/i);
    expect(dataRows[1]).toHaveTextContent("3");
    expect(dataRows[2]).toHaveAccessibleName(/fixture strategy ma rsi/i);
    expect(dataRows[2]).toHaveTextContent("1");
  });

  it("reranks automatically when the subscribed context changes", async () => {
    const send = vi.fn();
    const socket = Object.assign(new EventTarget(), { send, close: vi.fn() });
    vi.stubGlobal(
      "WebSocket",
      vi.fn(function () {
        return socket;
      }),
    );
    const complete = {
      ...fixtureEntries[1],
      rank: 1,
      experiment_id: "11111111-1111-4111-8111-111111111140",
      score: 99,
    };
    render(<Discovery />);
    await screen.findByRole("row", { name: /fixture strategy ma rsi/i });

    await act(async () => socket.dispatchEvent(new Event("open")));
    expect(send).toHaveBeenCalledWith(
      JSON.stringify({
        action: "subscribe",
        topic: "leaderboard",
        symbol: "BTCUSDT",
        timeframe: "5m",
        start: "2026-11-01T00:00:00.000Z",
        end: "2026-12-31T23:55:00.000Z",
      }),
    );
    vi.mocked(fetch).mockResolvedValueOnce(
      response([complete, { ...fixtureEntries[0], rank: 2 }]),
    );
    await act(async () =>
      socket.dispatchEvent(
        new MessageEvent("message", {
          data: JSON.stringify({ type: "leaderboard_updated" }),
        }),
      ),
    );
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveAccessibleName(/fixture strategy ma bb/i);
    expect(rows[0]).toHaveTextContent("99.0");
  });

  it("loads accessible experiment, strategy, parameters, and dataset details on selection", async () => {
    render(<Discovery />);
    const first = await screen.findByRole("button", {
      name: /select experiment 11111111-1111-4111-8111-111111111142/i,
    });

    fireEvent.click(first);

    const details = await screen.findByRole("region", {
      name: /selected experiment details/i,
    });
    await waitFor(() => {
      expect(details).toHaveTextContent("11111111-1111-4111-8111-111111111142");
      expect(details).toHaveTextContent("Version 3");
      expect(details).toHaveTextContent("fast_window");
      expect(details).toHaveTextContent("fixture-dataset-9f2ca71e");
    });
  });

  it("requests a selected trace only after the explicit trace action", async () => {
    const onViewTrace = vi.fn();
    render(<Discovery onViewTrace={onViewTrace} />);
    const id = fixtureEntries[0].experiment_id;
    fireEvent.click(
      await screen.findByRole("button", { name: `Select experiment ${id}` }),
    );

    const viewTrace = await screen.findByRole("button", {
      name: "Build and view historical trace",
    });
    expect(
      vi
        .mocked(fetch)
        .mock.calls.some(([input]) => String(input).endsWith("/trace")),
    ).toBe(false);

    fireEvent.click(viewTrace);

    expect(onViewTrace).toHaveBeenCalledWith(
      {
        id,
        symbol: "BTCUSDT",
        timeframe: "5m",
        dataset_start: "2026-01-01T00:00:00Z",
        dataset_end: "2026-03-31T23:55:00Z",
        dataset_hash: "fixture-dataset-9f2ca71e",
        strategy_definition_id: "fixture-strategy-ma-rsi",
        strategy_version: 3,
        parameters: {
          fast_window: 20,
          slow_window: 50,
          rsi_period: 14,
        },
        initial_equity: 10_000,
        fees_bps: 10,
        slippage_bps: 5,
        seed: 42,
        engine_version: "1",
        code_revision: "fixture-revision",
      },
      expect.arrayContaining([
        expect.objectContaining({
          entry_time: "2026-03-31T22:30:00Z",
          exit_reason: "reversal",
        }),
        expect.objectContaining({
          entry_time: "2026-03-31T23:40:00Z",
          exit_reason: "end_of_data",
        }),
      ]),
    );
  });

  it("selects a stored trade with keyboard and views its experiment context on Realtime", async () => {
    const onViewTrade = vi.fn();
    render(<Discovery onViewTrade={onViewTrade} />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );

    const trade = await screen.findByRole("button", {
      name: /select trade 2/i,
    });
    trade.focus();
    fireEvent.keyDown(trade, { key: "Enter" });
    fireEvent.click(trade);
    expect(trade).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "View on Realtime" }));
    expect(onViewTrade).toHaveBeenCalledWith({
      experimentId: "11111111-1111-4111-8111-111111111142",
      symbol: "BTCUSDT",
      timeframe: "5m",
      trade: expect.objectContaining({
        side: "short",
        entry_time: "2026-03-31T23:40:00Z",
        exit_reason: "end_of_data",
      }),
    });
  });

  it("does not expose an old trade after a new experiment is selected", async () => {
    render(<Discovery />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );
    await screen.findByRole("button", { name: /select trade 1/i });
    fireEvent.click(
      screen.getByRole("button", { name: /back to leaderboard/i }),
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111141/i,
      }),
    );
    expect(
      screen.queryByRole("button", { name: /select trade 1/i }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "View on Realtime" }),
    ).toBeNull();
  });

  it("keeps valid experiment details when the stored trades read fails", async () => {
    const original = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation((input, options) =>
      String(input).endsWith("/trades")
        ? Promise.resolve(response({ detail: "trades unavailable" }, 503))
        : original(input, options),
    );
    render(<Discovery />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "trades unavailable",
    );
    const details = screen.getByRole("region", {
      name: "Selected experiment details",
    });
    expect(details).toHaveTextContent("Version 3");
    expect(details).toHaveTextContent("fixture-dataset-9f2ca71e");
    expect(
      screen.queryByRole("button", { name: /select trade 1/i }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "View on Realtime" }),
    ).toBeNull();
  });

  it("ignores late stored trades after switching experiments", async () => {
    const original = vi.mocked(fetch).getMockImplementation()!;
    let resolveOld!: (response: Response) => void;
    vi.mocked(fetch).mockImplementation((input, options) =>
      String(input).endsWith("/11111111-1111-4111-8111-111111111142/trades")
        ? new Promise((resolve) => (resolveOld = resolve))
        : original(input, options),
    );
    render(<Discovery />);
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );
    await waitFor(() => expect(resolveOld).toBeTypeOf("function"));
    fireEvent.click(
      screen.getByRole("button", { name: /back to leaderboard/i }),
    );
    fireEvent.click(
      screen.getByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111141/i,
      }),
    );
    await act(async () =>
      resolveOld(
        response([{ side: "long", entry_time: "2026-03-31T22:30:00Z" }]),
      ),
    );
    expect(
      screen.queryByRole("button", { name: /select trade 1/i }),
    ).toBeNull();
  });

  it("omits Build & run tab, renders inline chart, and hands off to Backtest", async () => {
    const onLoadInBacktest = vi.fn();
    render(<Discovery onLoadInBacktest={onLoadInBacktest} />);

    expect(screen.queryByRole("tab", { name: /build & run/i })).toBeNull();
    fireEvent.click(
      await screen.findByRole("button", {
        name: /select experiment 11111111-1111-4111-8111-111111111142/i,
      }),
    );

    expect(
      await screen.findByLabelText("Experiment price chart"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Load in Backtest" }));
    expect(onLoadInBacktest).toHaveBeenCalledWith(
      expect.objectContaining({
        symbol: "BTCUSDT",
        timeframe: "5m",
        strategyDefinitionId: "fixture-strategy-ma-rsi",
        strategyVersion: 3,
      }),
    );
  });
});
