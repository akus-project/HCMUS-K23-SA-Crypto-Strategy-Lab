import { describe, expect, it } from "vitest";

import {
  adjacentTracePageIndex,
  initialTracePageIndexes,
  mergeTracePages,
  parseTracePage,
  parseTraceStatus,
  tracePageUrl,
  traceRequestUrl,
  traceStatusUrl,
  type TraceAvailableStatus,
  type TraceIdentity,
  type TracePage,
} from "./traceData";
import type { Candle } from "./marketData";

const identity: TraceIdentity = {
  id: "11111111-1111-4111-8111-111111111142",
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

const availableStatus = {
  id: identity.id,
  status: "available",
  inputs: {
    symbol: identity.symbol,
    timeframe: identity.timeframe,
    dataset_start: identity.dataset_start,
    dataset_end: identity.dataset_end,
    dataset_hash: identity.dataset_hash,
    strategy_definition_id: identity.strategy_definition_id,
    strategy_version: identity.strategy_version,
    parameters: identity.parameters,
    seed: identity.seed,
    engine_version: identity.engine_version,
    code_revision: identity.code_revision,
    initial_equity: identity.initial_equity,
    fees_bps: identity.fees_bps,
    slippage_bps: identity.slippage_bps,
  },
  dataset_hash: identity.dataset_hash,
  page_size: 1024,
  page_count: 1,
  point_count: 2,
  candle_start: identity.dataset_start,
  candle_end: identity.dataset_end,
};

function candle(open_time: string): Candle {
  return {
    symbol: "BTCUSDT",
    timeframe: "5m",
    open_time,
    open: 10,
    high: 12,
    low: 9,
    close: 11,
    volume: null,
    is_final: true,
  };
}

function page(
  pageIndex: number,
  candles: ReturnType<typeof candle>[],
): TracePage {
  return {
    id: identity.id,
    status: "available",
    inputs: availableStatus.inputs,
    dataset_hash: identity.dataset_hash,
    page_index: pageIndex,
    page_count: 1,
    page_size: 1024,
    candles,
    points: [
      {
        candle_open_time: "2026-01-01T00:00:00Z",
        signal_close_time: "2026-01-01T00:05:00Z",
        next_open_time: "2026-01-01T00:05:00Z",
        signal: "BUY",
        indicators: { sma_9: 10.5 },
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
}

describe("historical trace data", () => {
  it("builds only the selected experiment's same-origin trace routes", () => {
    expect(traceRequestUrl(identity.id)).toBe(
      `/api/experiments/${identity.id}/trace`,
    );
    expect(traceStatusUrl(identity.id)).toBe(
      `/api/experiments/${identity.id}/trace`,
    );
    expect(tracePageUrl(identity.id, 25)).toBe(
      `/api/experiments/${identity.id}/trace/pages/25`,
    );
    expect(() => tracePageUrl(identity.id, -1)).toThrow();
  });

  it("starts at the newest two pages and exposes only an adjacent unloaded page", () => {
    expect(initialTracePageIndexes(26)).toEqual([24, 25]);
    expect(initialTracePageIndexes(1)).toEqual([0]);
    expect(adjacentTracePageIndex([24, 25], 26, "older")).toBe(23);
    expect(adjacentTracePageIndex([24, 25], 26, "newer")).toBeNull();
    expect(adjacentTracePageIndex([0, 1], 26, "newer")).toBe(2);
    expect(adjacentTracePageIndex([0, 1], 26, "older")).toBeNull();
  });

  it("accepts a manifest only when it preserves the selected experiment identity", () => {
    const status = parseTraceStatus(availableStatus, identity);

    if (status.status !== "available") {
      throw new Error("Expected the available trace manifest.");
    }
    expect(status.page_count).toBe(1);
    expect(() =>
      parseTraceStatus(
        { ...availableStatus, inputs: { ...availableStatus.inputs, seed: 43 } },
        identity,
      ),
    ).toThrow(/identity/i);
  });

  it("rejects a manifest with a changed dataset or strategy identity", () => {
    expect(() =>
      parseTraceStatus(
        {
          ...availableStatus,
          inputs: { ...availableStatus.inputs, dataset_hash: "other" },
        },
        identity,
      ),
    ).toThrow(/identity/i);
    expect(() =>
      parseTraceStatus(
        {
          ...availableStatus,
          inputs: {
            ...availableStatus.inputs,
            strategy_definition_id: "different",
          },
        },
        identity,
      ),
    ).toThrow(/identity/i);
  });

  it("validates a page's identity, sequence, and engine-provided point timing", () => {
    const status = parseTraceStatus(
      availableStatus,
      identity,
    ) as TraceAvailableStatus;
    const result = parseTracePage(
      page(0, [
        candle("2026-01-01T00:00:00Z"),
        candle("2026-01-01T00:05:00Z"),
        candle("2026-01-01T00:10:00Z"),
      ]),
      identity,
      status,
      0,
    );

    expect(result.candles).toHaveLength(3);
    expect(result.points[0]).toMatchObject({
      signal: "BUY",
      indicators: { sma_9: 10.5 },
    });
    expect(result.points.at(-1)?.candle_open_time).not.toBe(
      identity.dataset_end,
    );
  });

  it("rejects wrong page indices, candle gaps, wrong context, and points outside their page", () => {
    const status = parseTraceStatus(
      availableStatus,
      identity,
    ) as TraceAvailableStatus;
    const valid = page(0, [
      candle("2026-01-01T00:00:00Z"),
      candle("2026-01-01T00:05:00Z"),
      candle("2026-01-01T00:10:00Z"),
    ]);
    expect(() => parseTracePage(valid, identity, status, 1)).toThrow(/page/i);
    expect(() =>
      parseTracePage(
        {
          ...valid,
          candles: [
            candle("2026-01-01T00:00:00Z"),
            candle("2026-01-01T00:10:00Z"),
            candle("2026-01-01T00:05:00Z"),
          ],
        },
        identity,
        status,
        0,
      ),
    ).toThrow(/order|sequence/i);
    expect(() =>
      parseTracePage({ ...valid, dataset_hash: "other" }, identity, status, 0),
    ).toThrow(/identity/i);
    expect(() =>
      parseTracePage(
        {
          ...valid,
          points: [
            {
              ...valid.points[0],
              candle_open_time: "2025-12-31T23:55:00Z",
            },
          ],
        },
        identity,
        status,
        0,
      ),
    ).toThrow(/point/i);
  });

  it("keeps loaded pages contiguous when combining candles", () => {
    const first = {
      ...page(0, [candle("2026-01-01T00:00:00Z")]),
      page_count: 2,
    };
    const second = {
      ...page(1, [candle("2026-01-01T00:05:00Z")]),
      page_count: 2,
    };

    expect(
      mergeTracePages([second, first]).map((item) => item.open_time),
    ).toEqual(["2026-01-01T00:00:00Z", "2026-01-01T00:05:00Z"]);
    expect(() =>
      mergeTracePages([first, { ...second, page_index: 2, page_count: 3 }]),
    ).toThrow(/adjacent/i);
  });
});
