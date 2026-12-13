import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ChartPanel } from "./ChartPanel";
import type {
  TraceAvailableStatus,
  TraceChartSelection,
  TraceIdentity,
  TracePage,
} from "../market/traceData";
import type { Candle } from "../market/marketData";

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  ColorType: { Solid: "solid" },
  HistogramSeries: {},
  LineSeries: {},
  LineStyle: { Solid: 0, Dotted: 1, Dashed: 2 },
  createSeriesMarkers: () => ({ setMarkers: vi.fn(), detach: vi.fn() }),
  createChart: () => ({
    addSeries: () => ({
      applyOptions: vi.fn(),
      setData: vi.fn(),
      update: vi.fn(),
    }),
    priceScale: () => ({ applyOptions: vi.fn() }),
    timeScale: () => ({
      applyOptions: vi.fn(),
      fitContent: vi.fn(),
    }),
    removeSeries: vi.fn(),
    remove: vi.fn(),
  }),
}));

const identity: TraceIdentity = {
  id: "11111111-1111-4111-8111-111111111143",
  symbol: "BTCUSDT",
  timeframe: "5m",
  dataset_start: "2026-01-01T00:00:00Z",
  dataset_end: "2026-01-01T00:10:00Z",
  dataset_hash: "verified-dataset",
  strategy_definition_id: "moving-average",
  strategy_version: 3,
  parameters: { fast_window: 9, slow_window: 21 },
  initial_equity: 10_000,
  fees_bps: 10,
  slippage_bps: 5,
  seed: 42,
  engine_version: "1",
  code_revision: "verified-revision",
};

const inputs = {
  symbol: identity.symbol,
  timeframe: identity.timeframe,
  dataset_start: identity.dataset_start,
  dataset_end: identity.dataset_end,
  dataset_hash: identity.dataset_hash,
  strategy_definition_id: identity.strategy_definition_id,
  strategy_version: identity.strategy_version,
  parameters: identity.parameters,
  initial_equity: identity.initial_equity,
  fees_bps: identity.fees_bps,
  slippage_bps: identity.slippage_bps,
  seed: identity.seed,
  engine_version: identity.engine_version,
  code_revision: identity.code_revision,
};

const available: TraceAvailableStatus = {
  id: identity.id,
  status: "available",
  inputs,
  dataset_hash: identity.dataset_hash,
  page_size: 1024,
  page_count: 1,
  point_count: 2,
  candle_start: identity.dataset_start,
  candle_end: identity.dataset_end,
};

const candles: Candle[] = [
  "2026-01-01T00:00:00Z",
  "2026-01-01T00:05:00Z",
  "2026-01-01T00:10:00Z",
].map((open_time) => ({
  symbol: identity.symbol,
  timeframe: identity.timeframe,
  open_time,
  open: 100,
  high: 102,
  low: 99,
  close: 101,
  volume: "1",
  is_final: true,
}));

const page: TracePage = {
  id: identity.id,
  status: "available",
  inputs,
  dataset_hash: identity.dataset_hash,
  page_index: 0,
  page_count: 1,
  page_size: 1024,
  candles,
  points: [
    {
      candle_open_time: "2026-01-01T00:00:00Z",
      signal_close_time: "2026-01-01T00:05:00Z",
      next_open_time: "2026-01-01T00:05:00Z",
      signal: "BUY",
      indicators: { sma_9: 100.5 },
      position: "long",
    },
    {
      candle_open_time: "2026-01-01T00:05:00Z",
      signal_close_time: "2026-01-01T00:10:00Z",
      next_open_time: "2026-01-01T00:10:00Z",
      signal: "HOLD",
      indicators: {},
      position: "long",
    },
  ],
};

function selection(status: TraceChartSelection["status"]): TraceChartSelection {
  return { identity, launchState: "accepted", status };
}

function renderChart(
  selectedTrace: TraceChartSelection,
  onTraceSnapshotChange = vi.fn(),
) {
  return render(
    <ChartPanel
      chart={{ id: 1, symbol: "BTCUSDT", timeframe: "5m" }}
      connected={false}
      liveCandle={null}
      historyRefreshKey={0}
      selectedTrace={selectedTrace}
      onTraceSnapshotChange={onTraceSnapshotChange}
      onSymbolChange={vi.fn()}
      onTimeframeChange={vi.fn()}
    />,
  );
}

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("shows the verified loaded window separately from the complete dataset", async () => {
  const onTraceSnapshotChange = vi.fn();
  const fetch = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
    const path = new URL(String(input), "http://localhost").pathname;
    return Promise.resolve(
      path.includes("/trace/pages/")
        ? new Response(JSON.stringify(page))
        : new Response("[]"),
    );
  });
  renderChart(selection(available), onTraceSnapshotChange);

  expect(
    await screen.findByRole("region", { name: "Historical trace window" }),
  ).toBeVisible();
  expect(screen.getByText("Historical")).toBeVisible();
  expect(screen.getByText("Loaded candles").parentElement).toHaveTextContent(
    "2026-01-01 00:00 UTC",
  );
  expect(screen.getByText("Complete dataset").parentElement).toHaveTextContent(
    "2026-01-01 00:10 UTC",
  );
  expect(fetch).toHaveBeenCalledWith(
    `/api/experiments/${identity.id}/trace/pages/0`,
    expect.objectContaining({ signal: expect.any(AbortSignal) }),
  );
  await waitFor(() => {
    expect(onTraceSnapshotChange).toHaveBeenLastCalledWith(
      1,
      expect.objectContaining({
        experimentId: identity.id,
        loadedCandleCount: 3,
        latestPoint: expect.objectContaining({
          signal: "HOLD",
          indicators: {},
        }),
      }),
    );
  });
});

it("starts narrow history details collapsed and toggles them", async () => {
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  vi.spyOn(globalThis, "fetch").mockImplementation((input) =>
    Promise.resolve(
      new Response(
        JSON.stringify(String(input).includes("/trace/pages/") ? page : []),
      ),
    ),
  );
  renderChart(selection(available));
  const toggle = await screen.findByRole("button", { name: "History details" });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByText("Loaded candles")).toBeVisible();
});

it("renders a pending trace state without presenting live candles as historical", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
    const path = new URL(String(input), "http://localhost").pathname;
    const status = {
      id: identity.id,
      status: "pending",
      inputs,
      job_id: "trace-job",
      status_url: `/api/experiments/${identity.id}/trace`,
    };
    return Promise.resolve(
      path.endsWith("/trace")
        ? new Response(JSON.stringify(status))
        : new Response("[]"),
    );
  });
  const view = renderChart(
    selection({
      id: identity.id,
      status: "pending",
      inputs,
      job_id: "trace-job",
      status_url: `/api/experiments/${identity.id}/trace`,
    }),
  );

  expect(await screen.findByText("Building historical trace…")).toBeVisible();
  expect(
    screen.queryByRole("region", { name: "Historical trace window" }),
  ).not.toBeInTheDocument();
  view.unmount();
});

it.each([
  ["unavailable", "dataset_mismatch", "Trace unavailable"],
  ["failed", "trace_build_failed", "Trace build failed"],
] as const)(
  "renders terminal %s state without historical pages",
  async (state, code, title) => {
    const fetch = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(() => Promise.resolve(new Response("[]")));
    renderChart(
      selection(
        state === "unavailable"
          ? {
              id: identity.id,
              status: "unavailable",
              inputs,
              reason: code,
            }
          : {
              id: identity.id,
              status: "failed",
              inputs,
              error: code,
            },
      ),
    );

    expect(await screen.findByText(title)).toBeVisible();
    expect(screen.getByText(code)).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Historical trace window" }),
    ).not.toBeInTheDocument();
    await waitFor(() => {
      expect(
        fetch.mock.calls.some(([input]) =>
          String(input).includes("/trace/pages/"),
        ),
      ).toBe(false);
    });
  },
);
