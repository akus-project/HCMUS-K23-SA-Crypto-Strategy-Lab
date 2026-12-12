import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  HistogramSeries: {},
  createSeriesMarkers: () => ({ setMarkers: () => {}, detach: () => {} }),
  createChart: () => ({
    addSeries: () => ({ setData: () => {}, update: () => {} }),
    priceScale: () => ({ applyOptions: () => {} }),
    timeScale: () => ({ applyOptions: () => {} }),
    remove: () => {},
  }),
}));

function getSymbolSelect(chartNumber: number) {
  return screen.getByLabelText(`Chart ${chartNumber} symbol`);
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

beforeEach(() => {
  window.history.replaceState(null, "", "/");
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockImplementation(() =>
        Promise.resolve(new Response("[]", { status: 200 })),
      ),
  );
  vi.stubGlobal(
    "WebSocket",
    class extends EventTarget {
      onopen: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onmessage: ((event: MessageEvent<string>) => void) | null = null;

      send() {}

      close() {}
    },
  );
});

describe("realtime dashboard", () => {
  it("navigates from an actual stored trade and clears only the matching chart selection", async () => {
    const id = "11111111-1111-4111-8111-111111111142";
    const trade = {
      side: "long",
      entry_time: "2026-03-31T22:30:00Z",
      entry_price: 47050,
      exit_time: "2026-03-31T23:40:00Z",
      exit_price: 47300,
      quantity: 1,
      pnl: 250,
      fees: 0,
      exit_reason: "reversal",
    };
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/leaderboard") {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                rank: 1,
                experiment_id: id,
                symbol: "BTCUSDT",
                timeframe: "5m",
                dataset_start: "2026-01-01T00:00:00Z",
                dataset_end: "2026-03-31T23:55:00Z",
                dataset_hash: "stored",
                strategy_definition_id: "strategy",
                strategy_version: 1,
                parameters: {},
                completed_at: "2026-04-01T00:00:00Z",
                score: 1,
                metrics: {
                  total_return: 0.1,
                  net_pnl: 250,
                  win_rate: 1,
                  max_drawdown: -0.1,
                  trade_count: 1,
                  profit_factor: 1,
                  sharpe_ratio: 1,
                },
              },
            ]),
          ),
        );
      }
      if (url.pathname === `/api/experiments/${id}`) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id,
              inputs: {
                symbol: "BTCUSDT",
                timeframe: "5m",
                dataset_start: "2026-01-01T00:00:00Z",
                dataset_end: "2026-03-31T23:55:00Z",
                dataset_hash: "stored",
                strategy_definition_id: "strategy",
                strategy_version: 1,
                parameters: {},
                seed: 1,
                engine_version: "1",
                code_revision: "test",
              },
            }),
          ),
        );
      }
      if (url.pathname.endsWith("/trades")) {
        return Promise.resolve(new Response(JSON.stringify([trade])));
      }
      return Promise.resolve(new Response("[]"));
    });
    window.history.replaceState(null, "", "#discovery/leaderboard");
    render(<App />);
    fireEvent.click(
      await screen.findByRole("button", { name: `Select experiment ${id}` }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "View on Realtime" }),
    );

    expect(window.location.hash).toBe("#realtime");
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(4);
    expect(cards[0]).toHaveTextContent("Clear");
    for (const card of cards.slice(1))
      expect(card).not.toHaveTextContent("Clear");
    fireEvent.click(
      screen.getByRole("button", { name: "Clear selected trade" }),
    );
    expect(
      screen.queryByRole("button", { name: "Clear selected trade" }),
    ).toBeNull();
    expect(getSymbolSelect(1)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(4)).toHaveValue("ETHUSDT");

    fireEvent.click(
      within(screen.getByRole("navigation", { name: "Workspace" })).getByRole(
        "button",
        { name: "Discovery" },
      ),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: `Select experiment ${id}` }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "View on Realtime" }),
    );
    expect(
      screen.getByRole("button", { name: "Clear selected trade" }),
    ).toBeInTheDocument();

    fireEvent.click(
      within(screen.getByRole("navigation", { name: "Workspace" })).getByRole(
        "button",
        { name: "Discovery" },
      ),
    );
    fireEvent.change(screen.getByRole("combobox", { name: "Timeframe" }), {
      target: { value: "15m" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Realtime 4/ }));
    expect(
      screen.queryByRole("button", { name: "Clear selected trade" }),
    ).toBeNull();
  });

  it("opens the Discovery leaderboard without reloading the page", async () => {
    render(<App />);

    fireEvent.click(screen.getAllByRole("button", { name: /discovery/i })[1]);

    expect(
      await screen.findByRole("heading", { name: "Discovery" }),
    ).toBeVisible();
    expect(window.location.hash).toBe("#discovery/leaderboard");
    expect(
      screen.getByRole("region", { name: "Leaderboard results" }),
    ).toBeVisible();
  });

  it("renders four independent charts with their own context", () => {
    render(<App />);

    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(getSymbolSelect(1)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(2)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(3)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(4)).toHaveValue("ETHUSDT");
    expect(screen.getByLabelText("Chart 1 timeframe 5m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 2 timeframe 15m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 3 timeframe 1h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 4 timeframe 4h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("changes the symbol of only the edited chart", () => {
    render(<App />);

    fireEvent.change(getSymbolSelect(1), { target: { value: "ETHUSDT" } });

    expect(getSymbolSelect(1)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(2)).toHaveValue("BTCUSDT");
    expect(getSymbolSelect(3)).toHaveValue("ETHUSDT");
    expect(getSymbolSelect(4)).toHaveValue("ETHUSDT");
  });

  it("changes the timeframe of only the edited chart", () => {
    render(<App />);

    fireEvent.click(screen.getByLabelText("Chart 1 timeframe 1h"));

    expect(screen.getByLabelText("Chart 1 timeframe 1h")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Chart 1 timeframe 5m")).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByLabelText("Chart 2 timeframe 15m")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("shows an empty state instead of presenting data as live", async () => {
    render(<App />);

    await waitFor(() =>
      expect(screen.getAllByText("No market data")).toHaveLength(4),
    );
    expect(screen.getByText("Feed disconnected")).toBeInTheDocument();
    expect(screen.queryByText("Live feed")).not.toBeInTheDocument();
  });

  it("loads history for each chart's own symbol and timeframe", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() =>
        Promise.resolve(new Response("[]", { status: 200 })),
      );

    render(<App />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));
    const requests = fetchMock.mock.calls.map(
      ([input]) => new URL(String(input), "http://localhost"),
    );

    expect(
      requests.map((request) => [
        request.searchParams.get("symbol"),
        request.searchParams.get("timeframe"),
      ]),
    ).toEqual([
      ["BTCUSDT", "5m"],
      ["BTCUSDT", "15m"],
      ["ETHUSDT", "1h"],
      ["ETHUSDT", "4h"],
    ]);
    expect(
      requests.every((request) => request.pathname === "/api/candles"),
    ).toBe(true);
  });

  it("reloads only the chart whose market context changes", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() =>
        Promise.resolve(new Response("[]", { status: 200 })),
      );

    render(<App />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));

    fireEvent.click(screen.getByLabelText("Chart 2 timeframe 1m"));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(5));
    const changedRequest = new URL(
      String(fetchMock.mock.calls[4][0]),
      "http://localhost",
    );
    expect(changedRequest.searchParams.get("symbol")).toBe("BTCUSDT");
    expect(changedRequest.searchParams.get("timeframe")).toBe("1m");
  });

  it("uses one WebSocket subscription for each chart context", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() =>
        Promise.resolve(new Response("[]", { status: 200 })),
      );
    const sockets: Array<{
      onopen: (() => void) | null;
      sent: string[];
      readyState: number;
    }> = [];

    class MockWebSocket {
      static OPEN = 1;
      onopen: (() => void) | null = null;
      sent: string[] = [];
      readyState = 0;

      constructor() {
        sockets.push(this);
      }

      send(message: string) {
        this.sent.push(message);
      }

      close() {}
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    render(<App />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));
    expect(sockets).toHaveLength(1);

    sockets[0].readyState = MockWebSocket.OPEN;
    sockets[0].onopen?.();

    expect(sockets[0].sent.map((message) => JSON.parse(message))).toEqual([
      {
        action: "subscribe",
        topic: "candle",
        symbol: "BTCUSDT",
        timeframe: "5m",
      },
      {
        action: "subscribe",
        topic: "candle",
        symbol: "BTCUSDT",
        timeframe: "15m",
      },
      {
        action: "subscribe",
        topic: "candle",
        symbol: "ETHUSDT",
        timeframe: "1h",
      },
      {
        action: "subscribe",
        topic: "candle",
        symbol: "ETHUSDT",
        timeframe: "4h",
      },
    ]);
  });

  it("updates only the panel matching a live candle context", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() =>
        Promise.resolve(new Response("[]", { status: 200 })),
      );
    const sockets: Array<{
      onmessage: ((event: MessageEvent<string>) => void) | null;
    }> = [];

    class MockWebSocket {
      static OPEN = 1;
      onopen: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onerror: (() => void) | null = null;
      onmessage: ((event: MessageEvent<string>) => void) | null = null;
      readyState = 0;

      constructor() {
        sockets.push(this);
      }

      send() {}

      close() {}
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    render(<App />);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));

    sockets[0]?.onmessage?.(
      new MessageEvent("message", {
        data: JSON.stringify({
          type: "candle",
          candle: {
            symbol: "BTCUSDT",
            timeframe: "5m",
            open_time: "2026-12-11T16:25:00Z",
            open: "68000.00",
            high: "68200.00",
            low: "67900.00",
            close: "68123.45",
            volume: null,
            is_final: true,
          },
        }),
      }),
    );

    await waitFor(() =>
      expect(screen.getAllByRole("article")[0]).toHaveTextContent("68,123.45"),
    );
    expect(screen.getAllByRole("article")[1]).not.toHaveTextContent(
      "68,123.45",
    );
    expect(screen.getAllByRole("article")[2]).not.toHaveTextContent(
      "68,123.45",
    );
    expect(screen.getAllByRole("article")[3]).not.toHaveTextContent(
      "68,123.45",
    );
  });

  it("shows a request error only in the chart whose history request failed", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const request = new URL(String(input), "http://localhost");
      if (request.searchParams.get("timeframe") === "15m") {
        return Promise.resolve(
          new Response(JSON.stringify({ detail: "market data unavailable" }), {
            status: 503,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });

    render(<App />);

    expect(await screen.findByText("Unable to load BTCUSDT 15m")).toBeVisible();
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByText("market data unavailable")).toBeVisible();
    expect(screen.getAllByText("No market data")).toHaveLength(3);
  });

  it("shows loading while a chart's history request is pending", () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      () => new Promise(() => {}),
    );

    render(<App />);

    expect(
      screen
        .getAllByRole("status")
        .some((status) =>
          status.textContent?.includes("Loading BTCUSDT 5m candles"),
        ),
    ).toBe(true);
  });

  it("keeps a chart stale after reconnect until its matching candle arrives", async () => {
    const sockets: Array<{
      onopen: (() => void) | null;
      onclose: (() => void) | null;
      onmessage: ((event: MessageEvent<string>) => void) | null;
      readyState: number;
    }> = [];

    class MockWebSocket {
      static OPEN = 1;
      onopen: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onmessage: ((event: MessageEvent<string>) => void) | null = null;
      readyState = 0;

      constructor() {
        sockets.push(this);
      }

      send() {}
      close() {}
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    render(<App />);

    sockets[0].readyState = MockWebSocket.OPEN;
    sockets[0].onopen?.();
    const candle = {
      symbol: "BTCUSDT",
      timeframe: "5m",
      open_time: "2026-12-11T16:25:00Z",
      open: "68000.00",
      high: "68200.00",
      low: "67900.00",
      close: "68123.45",
      volume: null,
      is_final: true,
    };
    sockets[0].onmessage?.(
      new MessageEvent("message", {
        data: JSON.stringify({ type: "candle", candle }),
      }),
    );
    expect(await screen.findByText("68,123.45")).toBeVisible();

    vi.useFakeTimers();
    act(() => sockets[0].onclose?.());
    expect(screen.getAllByText("Stale · showing last candle").length).toBe(1);
    act(() => vi.advanceTimersByTime(1_000));
    expect(sockets).toHaveLength(2);

    sockets[1].readyState = MockWebSocket.OPEN;
    sockets[1].onopen?.();
    expect(screen.getAllByText("Stale · showing last candle").length).toBe(1);

    act(() => {
      sockets[1].onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "candle",
            candle: { ...candle, close: "68150.00" },
          }),
        }),
      );
    });
    expect(screen.getByText("68,150")).toBeVisible();
    expect(screen.queryByText("Stale · showing last candle")).toBeNull();
  });

  it("clears stale state only for the matching timeframe after reconnect", async () => {
    vi.useFakeTimers();
    const sockets: Array<{
      onopen: (() => void) | null;
      onclose: (() => void) | null;
      onmessage: ((event: MessageEvent<string>) => void) | null;
      readyState: number;
    }> = [];

    class MockWebSocket {
      static OPEN = 1;
      onopen: (() => void) | null = null;
      onclose: (() => void) | null = null;
      onmessage: ((event: MessageEvent<string>) => void) | null = null;
      readyState = 0;

      constructor() {
        sockets.push(this);
      }

      send() {}
      close() {}
    }

    vi.stubGlobal("WebSocket", MockWebSocket);
    render(<App />);
    sockets[0].readyState = MockWebSocket.OPEN;
    sockets[0].onopen?.();

    const sendCandle = (
      socket: (typeof sockets)[number],
      timeframe: "5m" | "15m",
      close: string,
    ) =>
      socket.onmessage?.(
        new MessageEvent("message", {
          data: JSON.stringify({
            type: "candle",
            candle: {
              symbol: "BTCUSDT",
              timeframe,
              open_time: "2026-12-11T16:25:00Z",
              open: "68000.00",
              high: "68200.00",
              low: "67900.00",
              close,
              volume: "10.0",
              is_final: true,
            },
          }),
        }),
      );

    act(() => {
      sendCandle(sockets[0], "5m", "68100.00");
      sendCandle(sockets[0], "15m", "68050.00");
    });
    expect(screen.getByText("68,100")).toBeVisible();
    expect(screen.getByText("68,050")).toBeVisible();

    act(() => sockets[0].onclose?.());
    expect(screen.getAllByText("Stale · showing last candle")).toHaveLength(2);
    act(() => vi.advanceTimersByTime(1_000));
    sockets[1].readyState = MockWebSocket.OPEN;
    sockets[1].onopen?.();
    expect(screen.getAllByRole("article")[1]).toHaveClass("stale");

    act(() => sendCandle(sockets[1], "5m", "68125.00"));

    expect(screen.getByText("68,125")).toBeVisible();
    expect(screen.getAllByRole("article")[0]).not.toHaveClass("stale");
    expect(screen.getByText("68,050").closest("article")).toHaveClass("stale");
    expect(screen.getByText("68,125").closest("article")).not.toHaveClass(
      "stale",
    );
  });
});
