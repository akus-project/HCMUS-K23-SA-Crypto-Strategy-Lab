import {
  isSupportedSymbol,
  isSupportedTimeframe,
  type SupportedSymbol,
  type SupportedTimeframe,
} from "./chartContext";

export interface Candle {
  symbol: SupportedSymbol;
  timeframe: SupportedTimeframe;
  open_time: string;
  open: number | string;
  high: number | string;
  low: number | string;
  close: number | string;
  volume: number | string | null;
  is_final: boolean;
}

export interface StoredTrade {
  side: "long" | "short";
  entry_time: string;
  entry_price: number;
  exit_time: string;
  exit_price: number;
  quantity: number;
  pnl: number;
  fees: number;
  exit_reason: string;
}

export interface SelectedTrade {
  experimentId: string;
  symbol: SupportedSymbol;
  timeframe: SupportedTimeframe;
  trade: StoredTrade;
}

export const TIMEFRAME_MILLISECONDS: Record<SupportedTimeframe, number> = {
  "1m": 60_000,
  "5m": 300_000,
  "15m": 900_000,
  "1h": 3_600_000,
  "4h": 14_400_000,
};

export function tradeExitOpenTime(
  trade: StoredTrade,
  timeframe: SupportedTimeframe,
): number {
  const exitTime = Date.parse(trade.exit_time);
  return trade.exit_reason === "end_of_data"
    ? exitTime - TIMEFRAME_MILLISECONDS[timeframe]
    : exitTime;
}

export const HISTORY_CANDLE_COUNT = 100;

export function lastCandleOpen(
  date: string,
  timeframe: SupportedTimeframe,
): string {
  const nextMidnight = new Date(`${date}T00:00:00.000Z`);
  nextMidnight.setUTCDate(nextMidnight.getUTCDate() + 1);
  return new Date(
    nextMidnight.getTime() - TIMEFRAME_MILLISECONDS[timeframe],
  ).toISOString();
}

export function historyUrl(
  symbol: SupportedSymbol,
  timeframe: SupportedTimeframe,
  now = Date.now(),
): string {
  const interval = TIMEFRAME_MILLISECONDS[timeframe];
  const end = Math.floor(now / interval) * interval - interval;
  const start = end - interval * (HISTORY_CANDLE_COUNT - 1);
  const url = new URL("/api/candles", window.location.origin);
  url.searchParams.set("symbol", symbol);
  url.searchParams.set("timeframe", timeframe);
  url.searchParams.set("start", new Date(start).toISOString());
  url.searchParams.set("end", new Date(end).toISOString());
  return url.toString();
}

export function normalizeCandle(value: unknown): Candle | null {
  if (typeof value !== "object" || value === null) {
    return null;
  }
  const candle = value as Partial<Candle>;
  const timestamp =
    typeof candle.open_time === "string"
      ? Date.parse(candle.open_time)
      : Number.NaN;
  const prices = [candle.open, candle.high, candle.low, candle.close].map(
    Number,
  );
  if (
    !Number.isFinite(timestamp) ||
    !prices.every(Number.isFinite) ||
    typeof candle.symbol !== "string" ||
    !isSupportedSymbol(candle.symbol) ||
    typeof candle.timeframe !== "string" ||
    !isSupportedTimeframe(candle.timeframe) ||
    typeof candle.is_final !== "boolean"
  ) {
    return null;
  }
  const volume =
    candle.volume === null || candle.volume === undefined
      ? null
      : Number(candle.volume);
  if (volume !== null && !Number.isFinite(volume)) {
    return null;
  }
  return {
    symbol: candle.symbol,
    timeframe: candle.timeframe,
    open_time: new Date(timestamp).toISOString(),
    open: prices[0],
    high: prices[1],
    low: prices[2],
    close: prices[3],
    volume,
    is_final: candle.is_final,
  };
}

export function mergeCandles(
  current: readonly Candle[],
  incoming: Candle,
): Candle[] {
  const byOpenTime = new Map(
    current.map((candle) => [candle.open_time, candle]),
  );
  byOpenTime.set(incoming.open_time, incoming);
  return [...byOpenTime.values()].sort(
    (left, right) => Date.parse(left.open_time) - Date.parse(right.open_time),
  );
}

export function contextCandles(
  candles: readonly Candle[],
  symbol: SupportedSymbol,
  timeframe: SupportedTimeframe,
): Candle[] {
  return candles.filter(
    (candle) => candle.symbol === symbol && candle.timeframe === timeframe,
  );
}
