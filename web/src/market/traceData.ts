import type { SupportedSymbol, SupportedTimeframe } from "./chartContext";
import {
  normalizeCandle,
  TIMEFRAME_MILLISECONDS,
  type Candle,
  type StoredTrade,
} from "./marketData";

export const TRACE_PAGE_SIZE = 1024;

export interface TraceIdentity {
  id: string;
  symbol: SupportedSymbol;
  timeframe: SupportedTimeframe;
  dataset_start: string;
  dataset_end: string;
  dataset_hash: string;
  strategy_definition_id: string;
  strategy_version: number;
  parameters: Record<string, unknown>;
  initial_equity: number;
  fees_bps: number;
  slippage_bps: number;
  seed: number | null;
  engine_version: string;
  code_revision: string;
}

export type TraceState =
  "not_requested" | "pending" | "available" | "unavailable" | "failed";

interface TraceStatusBase {
  id: string;
  inputs: TraceInputs;
}

export interface TraceNotRequestedStatus extends TraceStatusBase {
  status: "not_requested";
}

export interface TracePendingStatus extends TraceStatusBase {
  status: "pending";
  job_id: string;
  status_url: string;
}

export interface TraceAvailableStatus extends TraceStatusBase {
  status: "available";
  page_size: number;
  page_count: number;
  point_count: number;
  dataset_hash: string;
  candle_start: string;
  candle_end: string;
}

export interface TraceUnavailableStatus extends TraceStatusBase {
  status: "unavailable";
  reason: string;
}

export interface TraceFailedStatus extends TraceStatusBase {
  status: "failed";
  error: string;
}

export type TraceStatus =
  | TraceNotRequestedStatus
  | TracePendingStatus
  | TraceAvailableStatus
  | TraceUnavailableStatus
  | TraceFailedStatus;

export interface TracePoint {
  candle_open_time: string;
  signal_close_time: string;
  next_open_time: string;
  signal: "BUY" | "SELL" | "HOLD";
  indicators: Record<string, number>;
  position: "long" | "short" | null;
}

export interface TracePage {
  id: string;
  status: "available";
  inputs: TraceStatus["inputs"];
  dataset_hash: string;
  page_index: number;
  page_count: number;
  page_size: number;
  candles: Candle[];
  points: TracePoint[];
}

export type TraceLaunchState =
  "context_mismatch" | "submitting" | "accepted" | "error";

export interface TraceChartSelection {
  identity: TraceIdentity;
  trades?: readonly StoredTrade[];
  launchState: TraceLaunchState;
  status?: TraceStatus;
  error?: string;
}

export type TraceViewPhase =
  | "context_mismatch"
  | "submitting"
  | "checking"
  | "pending"
  | "loading_pages"
  | "available"
  | "not_requested"
  | "unavailable"
  | "failed"
  | "error";

export interface TraceChartSnapshot {
  experimentId: string;
  phase: TraceViewPhase;
  status: TraceStatus | null;
  loadedCandleStart: string | null;
  loadedCandleEnd: string | null;
  loadedCandleCount: number;
  latestPoint: TracePoint | null;
  pageError: string | null;
  pageErrorIndex: number | null;
  error: string | null;
}

export type TraceInputs = Omit<TraceIdentity, "id">;

export function traceRequestUrl(experimentId: string): string {
  return `/api/experiments/${encodeURIComponent(experimentId)}/trace`;
}

export function traceStatusUrl(experimentId: string): string {
  return traceRequestUrl(experimentId);
}

export function tracePageUrl(experimentId: string, pageIndex: number): string {
  if (!Number.isInteger(pageIndex) || pageIndex < 0) {
    throw new RangeError("Trace page index must be a non-negative integer.");
  }
  return `${traceRequestUrl(experimentId)}/pages/${pageIndex}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredString(value: unknown): value is string {
  return typeof value === "string" && value.length > 0;
}

function sameParameters(left: unknown, right: unknown): boolean {
  const normalize = (value: unknown): unknown => {
    if (Array.isArray(value)) return value.map(normalize);
    if (isRecord(value)) {
      return Object.fromEntries(
        Object.keys(value)
          .sort()
          .map((key) => [key, normalize(value[key])]),
      );
    }
    return value;
  };
  return JSON.stringify(normalize(left)) === JSON.stringify(normalize(right));
}

function sameTimestamp(left: unknown, right: string): boolean {
  return (
    typeof left === "string" &&
    Number.isFinite(Date.parse(left)) &&
    Date.parse(left) === Date.parse(right)
  );
}

function assertIdentity(
  value: unknown,
  expected: TraceIdentity,
): asserts value is {
  [key: string]: unknown;
  id: string;
  inputs: TraceInputs;
} {
  if (!isRecord(value) || value.id !== expected.id || !isRecord(value.inputs)) {
    throw new Error(
      "Trace response identity did not match the selected experiment.",
    );
  }
  const inputs = value.inputs;
  if (
    inputs.symbol !== expected.symbol ||
    inputs.timeframe !== expected.timeframe ||
    !sameTimestamp(inputs.dataset_start, expected.dataset_start) ||
    !sameTimestamp(inputs.dataset_end, expected.dataset_end) ||
    inputs.dataset_hash !== expected.dataset_hash ||
    inputs.strategy_definition_id !== expected.strategy_definition_id ||
    inputs.strategy_version !== expected.strategy_version ||
    !sameParameters(inputs.parameters, expected.parameters) ||
    inputs.initial_equity !== expected.initial_equity ||
    inputs.fees_bps !== expected.fees_bps ||
    inputs.slippage_bps !== expected.slippage_bps ||
    inputs.seed !== expected.seed ||
    inputs.engine_version !== expected.engine_version ||
    inputs.code_revision !== expected.code_revision
  ) {
    throw new Error(
      "Trace response identity did not match the selected experiment.",
    );
  }
}

function candleCount(identity: TraceIdentity): number {
  const start = Date.parse(identity.dataset_start);
  const end = Date.parse(identity.dataset_end);
  const interval = TIMEFRAME_MILLISECONDS[identity.timeframe];
  if (
    !Number.isFinite(start) ||
    !Number.isFinite(end) ||
    end < start ||
    (end - start) % interval !== 0
  ) {
    throw new Error("Trace dataset bounds are invalid.");
  }
  return (end - start) / interval + 1;
}

export function parseTraceStatus(
  value: unknown,
  expected: TraceIdentity,
): TraceStatus {
  assertIdentity(value, expected);
  const status = value.status;
  if (
    status !== "not_requested" &&
    status !== "pending" &&
    status !== "available" &&
    status !== "unavailable" &&
    status !== "failed"
  ) {
    throw new Error("Trace status response had an unknown state.");
  }
  if (status === "not_requested") {
    return value as unknown as TraceStatus;
  }
  if (status === "pending") {
    const result = value as unknown as TracePendingStatus;
    if (!requiredString(result.job_id) || !requiredString(result.status_url)) {
      throw new Error("Pending trace status is missing its job identity.");
    }
    return result;
  }
  if (status === "unavailable") {
    const result = value as unknown as TraceUnavailableStatus;
    if (!requiredString(result.reason)) {
      throw new Error("Unavailable trace status is missing its reason.");
    }
    return result;
  }
  if (status === "failed") {
    const result = value as unknown as TraceFailedStatus;
    if (!requiredString(result.error)) {
      throw new Error("Failed trace status is missing its error code.");
    }
    return result;
  }
  if (status === "available") {
    const result = value as unknown as TraceAvailableStatus;
    const expectedCount = candleCount(expected);
    if (
      result.dataset_hash !== expected.dataset_hash ||
      !sameTimestamp(result.candle_start, expected.dataset_start) ||
      !sameTimestamp(result.candle_end, expected.dataset_end) ||
      result.page_size !== TRACE_PAGE_SIZE ||
      !Number.isInteger(result.page_count) ||
      result.page_count !== Math.ceil(expectedCount / TRACE_PAGE_SIZE) ||
      !Number.isInteger(result.point_count) ||
      result.point_count < 0
    ) {
      throw new Error(
        "Available trace manifest did not match the dataset identity.",
      );
    }
    return result;
  }
  throw new Error("Trace status response had an unknown state.");
}

function parsePoint(value: unknown, identity: TraceIdentity): TracePoint {
  if (!isRecord(value)) throw new Error("Trace point is malformed.");
  const open =
    typeof value.candle_open_time === "string"
      ? Date.parse(value.candle_open_time)
      : Number.NaN;
  const close =
    typeof value.signal_close_time === "string"
      ? Date.parse(value.signal_close_time)
      : Number.NaN;
  const next =
    typeof value.next_open_time === "string"
      ? Date.parse(value.next_open_time)
      : Number.NaN;
  const interval = TIMEFRAME_MILLISECONDS[identity.timeframe];
  if (
    !Number.isFinite(open) ||
    close !== open + interval ||
    next !== close ||
    open >= Date.parse(identity.dataset_end) ||
    !["BUY", "SELL", "HOLD"].includes(String(value.signal)) ||
    !["long", "short", null].includes(value.position as string | null) ||
    !isRecord(value.indicators) ||
    Object.values(value.indicators).some(
      (indicator) =>
        typeof indicator !== "number" || !Number.isFinite(indicator),
    )
  ) {
    throw new Error("Trace point timing or engine snapshot is invalid.");
  }
  return {
    candle_open_time: new Date(open).toISOString(),
    signal_close_time: new Date(close).toISOString(),
    next_open_time: new Date(next).toISOString(),
    signal: value.signal as TracePoint["signal"],
    indicators: value.indicators as Record<string, number>,
    position: value.position as TracePoint["position"],
  };
}

export function parseTracePage(
  value: unknown,
  identity: TraceIdentity,
  manifest: TraceAvailableStatus,
  expectedPageIndex: number,
): TracePage {
  assertIdentity(value, identity);
  if (!isRecord(value)) throw new Error("Trace page is malformed.");
  if (
    value.status !== "available" ||
    value.dataset_hash !== manifest.dataset_hash ||
    value.page_index !== expectedPageIndex ||
    value.page_count !== manifest.page_count ||
    value.page_size !== manifest.page_size ||
    !Array.isArray(value.candles) ||
    !Array.isArray(value.points)
  ) {
    throw new Error("Trace page identity or index did not match its manifest.");
  }
  const interval = TIMEFRAME_MILLISECONDS[identity.timeframe];
  const totalCandles = candleCount(identity);
  const offset = expectedPageIndex * manifest.page_size;
  const expectedLength = Math.min(manifest.page_size, totalCandles - offset);
  if (
    !Number.isInteger(expectedPageIndex) ||
    expectedPageIndex < 0 ||
    expectedPageIndex >= manifest.page_count ||
    value.candles.length !== expectedLength
  ) {
    throw new Error("Trace page candle sequence has an invalid length.");
  }
  const candles = value.candles.map(normalizeCandle);
  if (
    candles.some(
      (item) =>
        item === null ||
        item.symbol !== identity.symbol ||
        item.timeframe !== identity.timeframe ||
        !item.is_final,
    )
  ) {
    throw new Error(
      "Trace page contains a candle with the wrong identity or finality.",
    );
  }
  const normalizedCandles = candles as Candle[];
  const firstTime = Date.parse(identity.dataset_start) + offset * interval;
  if (
    normalizedCandles.some(
      (item, index) =>
        Date.parse(item.open_time) !== firstTime + index * interval,
    )
  ) {
    throw new Error(
      "Trace page candle sequence is out of order or incomplete.",
    );
  }

  const points = value.points.map((point) => parsePoint(point, identity));
  const candleTimes = new Set(normalizedCandles.map((item) => item.open_time));
  if (
    points.some(
      (point, index) =>
        !candleTimes.has(point.candle_open_time) ||
        (index > 0 &&
          Date.parse(points[index - 1].candle_open_time) >=
            Date.parse(point.candle_open_time)),
    )
  ) {
    throw new Error("Trace points are not ordered within their candle page.");
  }
  return {
    id: identity.id,
    status: "available",
    inputs: value.inputs as TraceInputs,
    dataset_hash: manifest.dataset_hash,
    page_index: expectedPageIndex,
    page_count: manifest.page_count,
    page_size: manifest.page_size,
    candles: normalizedCandles,
    points,
  };
}

export function initialTracePageIndexes(pageCount: number): number[] {
  if (!Number.isInteger(pageCount) || pageCount < 1) {
    throw new RangeError("Trace page count must be a positive integer.");
  }
  return Array.from(
    { length: Math.min(2, pageCount) },
    (_, index) => pageCount - Math.min(2, pageCount) + index,
  );
}

export function adjacentTracePageIndex(
  loadedPageIndexes: readonly number[],
  pageCount: number,
  direction: "older" | "newer",
): number | null {
  if (loadedPageIndexes.length === 0) return null;
  const sorted = [...loadedPageIndexes].sort((left, right) => left - right);
  if (sorted.some((index, offset) => index !== sorted[0] + offset)) {
    throw new Error("Loaded trace pages must remain adjacent.");
  }
  const next = direction === "older" ? sorted[0] - 1 : sorted.at(-1)! + 1;
  return next >= 0 && next < pageCount ? next : null;
}

export function mergeTracePages(pages: readonly TracePage[]): Candle[] {
  if (pages.length === 0) return [];
  const sorted = [...pages].sort(
    (left, right) => left.page_index - right.page_index,
  );
  const first = sorted[0];
  for (let index = 0; index < sorted.length; index += 1) {
    const page = sorted[index];
    if (
      page.page_index !== first.page_index + index ||
      page.id !== first.id ||
      page.dataset_hash !== first.dataset_hash ||
      page.page_count !== first.page_count ||
      page.page_size !== first.page_size
    ) {
      throw new Error(
        "Loaded trace pages must be adjacent and share one identity.",
      );
    }
    if (
      index > 0 &&
      Date.parse(page.candles[0].open_time) <=
        Date.parse(sorted[index - 1].candles.at(-1)!.open_time)
    ) {
      throw new Error("Adjacent trace pages are out of candle order.");
    }
  }
  return sorted.flatMap((page) => page.candles);
}
