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

type ChartTimeScaleMock = {
  fitContent: () => void;
  getVisibleRange: () => { from: number; to: number } | null;
  setVisibleRange: (range: { from: number; to: number }) => void;
};

const chartTimeScales = vi.hoisted(() => [] as ChartTimeScaleMock[]);

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  HistogramSeries: {},
  LineSeries: {},
  createSeriesMarkers: () => ({ setMarkers: () => {}, detach: () => {} }),
  createChart: () => ({
    addSeries: () => ({
      applyOptions: () => {},
      setData: () => {},
      update: () => {},
    }),
    priceScale: () => ({ applyOptions: () => {} }),
    timeScale: () => {
      let visibleRange: { from: number; to: number } | null = null;
      const scale = {
        applyOptions: () => {},
        fitContent: vi.fn(() => {
          visibleRange = null;
        }),
        getVisibleRange: vi.fn(() => visibleRange),
        setVisibleRange: vi.fn((range: { from: number; to: number }) => {
          visibleRange = range;
        }),
      };
      chartTimeScales.push(scale);
      return scale;
    },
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
  chartTimeScales.length = 0;
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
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
  it("toggles between light and dark mode and persists the choice", () => {
    window.localStorage.removeItem("csl-theme");
    document.documentElement.classList.remove("dark");
    document.documentElement.removeAttribute("data-theme");
    render(<App />);

    const toggle = screen.getByRole("button", { name: "Switch to dark mode" });
    fireEvent.click(toggle);
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("csl-theme")).toBe("dark");
    expect(
      screen.getByRole("button", { name: "Switch to light mode" }),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Switch to light mode" }),
    );
    expect(document.documentElement).not.toHaveClass("dark");
    expect(window.localStorage.getItem("csl-theme")).toBe("light");
  });

  it("opens News through the navigation bar and preserves independent chart selections", async () => {
    render(<App />);
    fireEvent.change(getSymbolSelect(1), { target: { value: "ETHUSDT" } });
    fireEvent.click(screen.getByRole("button", { name: "News" }));
    expect(window.location.hash).toBe("#news");
    expect(
      await screen.findByRole("heading", { name: "News", level: 1 }),
    ).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: /Realtime 4/ }));
    expect(getSymbolSelect(1)).toHaveValue("ETHUSDT");
  });

  it("opens the Backtest workspace from its navigation tab", async () => {
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Backtest" }));

    expect(window.location.hash).toBe("#backtest");
    expect(
      await screen.findByRole("heading", { name: "Backtest", level: 1 }),
    ).toBeVisible();
  });

  it("uses one workspace navigation and opens a filtered command dialog by keyboard", () => {
    render(<App />);

    expect(screen.getAllByRole("navigation")).toHaveLength(1);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const dialog = screen.getByRole("dialog", { name: "Go to workspace" });
    const filter = within(dialog).getByRole("searchbox", {
      name: "Find workspace",
    });
    expect(filter).toHaveFocus();
    fireEvent.change(filter, { target: { value: "disc" } });
    expect(
      within(dialog).queryByRole("button", { name: /Realtime/ }),
    ).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Discovery" }));

    expect(dialog).not.toBeVisible();
    expect(window.location.hash).toBe("#discovery/leaderboard");
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    expect(filter).toHaveValue("");
    fireEvent.change(filter, { target: { value: "unavailable" } });
    expect(within(dialog).getByRole("status")).toHaveTextContent(
      "No matching workspace.",
    );
    fireEvent(dialog, new Event("cancel", { bubbles: true, cancelable: true }));
    expect(dialog).not.toBeVisible();
  });

  it("collapses the inspector and returns keyboard focus without resetting charts", () => {
    render(<App />);
    const trigger = screen.getByRole("button", { name: "Context" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(
      screen.queryByRole("complementary", { name: "Inspector" }),
    ).toBeNull();
    fireEvent.click(trigger);
    const inspector = screen.getByRole("complementary", { name: "Inspector" });
    expect(screen.getByRole("button", { name: "Close context" })).toHaveFocus();
    fireEvent.keyDown(inspector, { key: "Escape" });
    expect(trigger).toHaveFocus();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    expect(screen.getAllByRole("article")).toHaveLength(4);
    expect(getSymbolSelect(1)).toHaveValue("BTCUSDT");
  });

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

  it("requests a selected trace and initially loads only its newest two verified pages", async () => {
    const id = "11111111-1111-4111-8111-111111111142";
    const start = Date.parse("2026-01-01T00:00:00Z");
    const pageSize = 1024;
    const pageCount = 26;
    const inputIdentity = {
      symbol: "BTCUSDT",
      timeframe: "5m",
      dataset_start: "2026-01-01T00:00:00Z",
      dataset_end: "2026-03-31T23:55:00Z",
      dataset_hash: "verified-90-day-data",
      strategy_definition_id: "strategy",
      strategy_version: 1,
      parameters: { window: 9 },
      initial_equity: 10_000,
      fees_bps: 10,
      slippage_bps: 5,
      seed: 1,
      engine_version: "1",
      code_revision: "verified-revision",
    };
    const storedTrade = {
      side: "long",
      entry_time: "2026-03-31T23:40:00Z",
      entry_price: 67000,
      exit_time: "2026-04-01T00:00:00Z",
      exit_price: 67050,
      quantity: 1,
      pnl: 50,
      fees: 0,
      exit_reason: "end_of_data",
    };
    const received: Array<{ method: string; path: string }> = [];
    const candlesForPage = (pageIndex: number) => {
      const offset = pageIndex * pageSize;
      const length = Math.min(pageSize, 25_920 - offset);
      return Array.from({ length }, (_, index) => ({
        ...inputIdentity,
        open_time: new Date(start + (offset + index) * 300_000).toISOString(),
        open: 67_000,
        high: 67_100,
        low: 66_900,
        close: 67_050,
        volume: "1",
        is_final: true,
      }));
    };
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = new URL(String(input), "http://localhost");
      const method = init?.method ?? "GET";
      received.push({ method, path: url.pathname });
      if (url.pathname === "/api/leaderboard") {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                rank: 1,
                experiment_id: id,
                symbol: "BTCUSDT",
                timeframe: "5m",
                dataset_start: inputIdentity.dataset_start,
                dataset_end: inputIdentity.dataset_end,
                dataset_hash: inputIdentity.dataset_hash,
                strategy_definition_id: inputIdentity.strategy_definition_id,
                strategy_version: 1,
                parameters: inputIdentity.parameters,
                completed_at: "2026-04-01T00:00:00Z",
                score: 1,
                metrics: {
                  total_return: 0.1,
                  net_pnl: 100,
                  win_rate: 1,
                  max_drawdown: 0,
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
          new Response(JSON.stringify({ id, inputs: inputIdentity })),
        );
      }
      if (url.pathname.endsWith("/trades")) {
        return Promise.resolve(new Response(JSON.stringify([storedTrade])));
      }
      if (url.pathname === `/api/experiments/${id}/trace`) {
        if (method === "POST") {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                id,
                status: "pending",
                inputs: inputIdentity,
                job_id: "trace-job",
                status_url: `/api/experiments/${id}/trace`,
              }),
              { status: 202 },
            ),
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id,
              status: "available",
              inputs: inputIdentity,
              dataset_hash: inputIdentity.dataset_hash,
              page_size: pageSize,
              page_count: pageCount,
              point_count: 25_919,
              candle_start: inputIdentity.dataset_start,
              candle_end: inputIdentity.dataset_end,
            }),
          ),
        );
      }
      const pageMatch = url.pathname.match(/\/trace\/pages\/(\d+)$/);
      if (pageMatch) {
        const pageIndex = Number(pageMatch[1]);
        const latestSignalTime = new Date(start + 25_918 * 300_000);
        const latestSignalClose = new Date(
          latestSignalTime.getTime() + 300_000,
        );
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id,
              status: "available",
              inputs: inputIdentity,
              dataset_hash: inputIdentity.dataset_hash,
              page_index: pageIndex,
              page_count: pageCount,
              page_size: pageSize,
              candles: candlesForPage(pageIndex),
              points:
                pageIndex === 25
                  ? [
                      {
                        candle_open_time: latestSignalTime.toISOString(),
                        signal_close_time: latestSignalClose.toISOString(),
                        next_open_time: latestSignalClose.toISOString(),
                        signal: "BUY",
                        indicators: { sma_9: 67_025 },
                        position: "long",
                      },
                    ]
                  : [],
            }),
          ),
        );
      }
      return Promise.resolve(new Response("[]"));
    });
    window.history.replaceState(null, "", "#discovery/leaderboard");
    render(<App />);

    fireEvent.click(
      await screen.findByRole("button", { name: `Select experiment ${id}` }),
    );
    fireEvent.click(
      await screen.findByRole("button", {
        name: "Build and view historical trace",
      }),
    );

    expect(await screen.findByText("Historical")).toBeVisible();
    expect(received).toContainEqual({
      method: "POST",
      path: `/api/experiments/${id}/trace`,
    });
    expect(
      received.filter((item) => item.path.includes("/trace/pages/")),
    ).toEqual([
      { method: "GET", path: `/api/experiments/${id}/trace/pages/24` },
      { method: "GET", path: `/api/experiments/${id}/trace/pages/25` },
    ]);
    const panels = screen.getAllByRole("article");
    const traceTimeScale = chartTimeScales[0];
    expect(panels[0]).toHaveTextContent("Historical");
    expect(
      panels
        .slice(1)
        .every((panel) => !panel.textContent?.includes("Historical")),
    ).toBe(true);
    expect(await screen.findByText("Engine indicators")).toBeVisible();
    expect(await screen.findByText("sma_9")).toBeVisible();
    const traceRequests = received.filter((item) =>
      item.path.includes("/trace"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Close context" }));
    expect(panels[0]).toHaveTextContent("Historical");
    fireEvent.click(screen.getByRole("button", { name: "Context" }));
    expect(await screen.findByText("sma_9")).toBeVisible();
    expect(received.filter((item) => item.path.includes("/trace"))).toEqual(
      traceRequests,
    );

    const userViewport = { from: 1_774_982_400, to: 1_775_068_800 };
    traceTimeScale.setVisibleRange(userViewport);
    fireEvent.click(
      within(panels[0]).getByRole("button", { name: "History details" }),
    );
    fireEvent.click(
      within(panels[0]).getByRole("button", {
        name: "Load older historical page",
      }),
    );
    await waitFor(() => {
      expect(received).toContainEqual({
        method: "GET",
        path: `/api/experiments/${id}/trace/pages/23`,
      });
    });
    await waitFor(() => {
      expect(
        within(panels[0]).getByText("Loaded candles").parentElement,
      ).toHaveTextContent("2026-03-23 18:40 UTC");
    });
    expect(traceTimeScale.getVisibleRange()).toEqual(userViewport);

    fireEvent.click(screen.getByRole("button", { name: "Discovery" }));
    fireEvent.click(
      await screen.findByRole("button", { name: `Select experiment ${id}` }),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "View on Realtime" }),
    );
    expect(await screen.findByText("Historical")).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Clear selected trade" }),
    ).toBeVisible();
    expect(
      received.filter((request) => request.method === "POST"),
    ).toHaveLength(1);

    fireEvent.click(
      within(screen.getAllByRole("article")[0]).getByRole("button", {
        name: "Clear historical trace",
      }),
    );
    await waitFor(() => {
      expect(
        within(screen.getAllByRole("article")[0]).queryByRole("region", {
          name: "Historical trace window",
        }),
      ).not.toBeInTheDocument();
    });
    expect(screen.getByText("No strategy selected")).toBeVisible();
  });

  it("shows a chart-context mismatch without requesting a trace or reading pages", async () => {
    const id = "11111111-1111-4111-8111-111111111142";
    const inputIdentity = {
      symbol: "BTCUSDT",
      timeframe: "5m",
      dataset_start: "2026-01-01T00:00:00Z",
      dataset_end: "2026-03-31T23:55:00Z",
      dataset_hash: "stored",
      strategy_definition_id: "strategy",
      strategy_version: 1,
      parameters: {},
      initial_equity: 10_000,
      fees_bps: 10,
      slippage_bps: 5,
      seed: 1,
      engine_version: "1",
      code_revision: "test",
    };
    const requests: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = new URL(String(input), "http://localhost");
      requests.push(url.pathname);
      if (url.pathname === "/api/leaderboard") {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                rank: 1,
                experiment_id: id,
                symbol: "BTCUSDT",
                timeframe: "5m",
                dataset_start: inputIdentity.dataset_start,
                dataset_end: inputIdentity.dataset_end,
                dataset_hash: inputIdentity.dataset_hash,
                strategy_definition_id: "strategy",
                strategy_version: 1,
                parameters: {},
                completed_at: "2026-04-01T00:00:00Z",
                score: 1,
                metrics: {
                  total_return: 0,
                  net_pnl: 0,
                  win_rate: 0,
                  max_drawdown: 0,
                  trade_count: 0,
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
          new Response(JSON.stringify({ id, inputs: inputIdentity })),
        );
      }
      return Promise.resolve(new Response("[]"));
    });
    window.history.replaceState(null, "", "#discovery/leaderboard");
    render(<App />);

    fireEvent.click(await screen.findByRole("button", { name: /Realtime 4/ }));
    fireEvent.click(screen.getByLabelText("Chart 1 timeframe 1h"));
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
      await screen.findByRole("button", {
        name: "Build and view historical trace",
      }),
    );

    expect(await screen.findByText(/Context mismatch/)).toBeVisible();
    expect(requests.some((path) => path.endsWith("/trace"))).toBe(false);
    expect(requests.some((path) => path.includes("/trace/pages/"))).toBe(false);
  });

  it("opens the Discovery leaderboard without reloading the page", async () => {
    render(<App />);

    fireEvent.click(
      within(screen.getByRole("navigation", { name: "Workspace" })).getByRole(
        "button",
        { name: "Discovery" },
      ),
    );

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

  it("routes legacy #discovery/build hash directly to Backtest", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/strategies") {
        return Promise.resolve(
          new Response(JSON.stringify({ strategies: [] }), { status: 200 }),
        );
      }
      if (url.pathname === "/api/strategy-definitions") {
        return Promise.resolve(
          new Response(JSON.stringify({ definitions: [] }), { status: 200 }),
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });
    window.history.replaceState(null, "", "#discovery/build");
    render(<App />);
    expect(
      await screen.findByRole("heading", { name: "Backtest" }),
    ).toBeVisible();
  });
});
