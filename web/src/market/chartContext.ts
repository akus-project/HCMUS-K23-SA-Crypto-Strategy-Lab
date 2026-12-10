export const SUPPORTED_SYMBOLS = ["BTCUSDT", "ETHUSDT"] as const;
export type SupportedSymbol = (typeof SUPPORTED_SYMBOLS)[number];

export const SUPPORTED_TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h"] as const;
export type SupportedTimeframe = (typeof SUPPORTED_TIMEFRAMES)[number];

export interface ChartContext {
  readonly id: number;
  readonly symbol: SupportedSymbol;
  readonly timeframe: SupportedTimeframe;
}

export type ChartContextPatch = Partial<
  Pick<ChartContext, "symbol" | "timeframe">
>;

export const DEFAULT_CHART_CONTEXTS: readonly ChartContext[] = [
  { id: 1, symbol: "BTCUSDT", timeframe: "5m" },
  { id: 2, symbol: "BTCUSDT", timeframe: "15m" },
  { id: 3, symbol: "ETHUSDT", timeframe: "1h" },
  { id: 4, symbol: "ETHUSDT", timeframe: "4h" },
];

export function isSupportedSymbol(value: string): value is SupportedSymbol {
  return (SUPPORTED_SYMBOLS as readonly string[]).includes(value);
}

export function isSupportedTimeframe(
  value: string,
): value is SupportedTimeframe {
  return (SUPPORTED_TIMEFRAMES as readonly string[]).includes(value);
}

export function updateChartContext(
  charts: readonly ChartContext[],
  id: number,
  patch: ChartContextPatch,
): ChartContext[] {
  return charts.map((chart) =>
    chart.id === id ? { ...chart, ...patch } : chart,
  );
}
