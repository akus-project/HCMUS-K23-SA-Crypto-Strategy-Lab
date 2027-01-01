import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { ChevronDown } from "lucide-react";

import { readJson } from "../api";
import { researchFetch as fetch } from "../syntheticAuth";
import {
  normalizeCandle,
  type Candle,
  type StoredTrade,
} from "../market/marketData";
import { ExperimentChart } from "./ExperimentChart";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Select } from "./ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "./ui/table";

type SchemaProperty = {
  type?: "integer" | "number" | "string" | "boolean";
  minimum?: number;
  maximum?: number;
  enum?: readonly (string | number)[];
};

type ParameterSchema = {
  properties?: Record<string, SchemaProperty>;
  required?: readonly string[];
};

type RegisteredStrategy = {
  id: string;
  parameter_schema: ParameterSchema;
};

type StrategyDefinitionOption = {
  strategy_id: string;
  version: number;
  strategy_type: string;
  name: string;
  category?: string | null;
  parameters: Record<string, unknown>;
};

type BacktestMetrics = {
  total_return: number | null;
  net_pnl: number | null;
  win_rate: number | null;
  max_drawdown: number | null;
  trade_count: number | null;
  profit_factor: number | null;
  sharpe_ratio: number | null;
};

type BacktestRunResponse = {
  id: string | null;
  metrics: BacktestMetrics;
  dataset_hash: string;
  trades?: StoredTrade[];
};

type SearchRunStatus = {
  id: string;
  state: string;
  tested: number;
  current_candidate: number | null;
  failure_count: number;
  stop_reason: string | null;
};

type SearchLeaderboardEntry = {
  rank: number;
  experiment_id: string;
  symbol: string;
  timeframe: string;
  dataset_start: string;
  dataset_end: string;
  dataset_hash: string;
  strategy_definition_id: string;
  strategy_version: number;
  parameters: Record<string, unknown>;
  score: number;
  metrics: BacktestMetrics;
};

type BacktestResult = {
  id: string | null;
  symbol: string;
  timeframe: string;
  datasetStart: string;
  datasetEnd: string;
  datasetHash: string;
  strategyDefinitionId: string | null;
  strategyVersion: number | null;
  strategyName: string;
  parameters: Record<string, unknown>;
  initialEquity: number;
  feesBps: number;
  slippageBps: number;
  seed: number | null;
  metrics: BacktestMetrics;
};

export interface BacktestPreset {
  symbol: string;
  timeframe: string;
  start: string;
  end: string;
  strategyDefinitionId: string;
  strategyVersion: number;
  initialEquity?: number;
  feesBps?: number;
  slippageBps?: number;
  seed?: number | null;
}

interface BacktestProps {
  preset?: BacktestPreset | null;
  onPresetConsumed?: () => void;
}

type BacktestMode = "single" | "search";
type StrategySource = "saved" | "builtin";

const CANDLE_MINUTES: Record<string, number> = {
  "5m": 5,
  "15m": 15,
  "1h": 60,
  "4h": 240,
};

const STRATEGY_META: Record<string, { label: string; hint: string }> = {
  moving_average: {
    label: "Moving Average Crossover",
    hint: "Buys when the fast moving average is above the slow moving average, sells when below.",
  },
  rsi: {
    label: "RSI Momentum",
    hint: "Buys when RSI drops into oversold territory and sells when RSI reaches overbought.",
  },
  bollinger_bands: {
    label: "Bollinger Bands",
    hint: "Trades price moves beyond upper and lower standard-deviation bands around the average.",
  },
  support_resistance: {
    label: "Support & Resistance",
    hint: "Trades breakouts and rebounds around recent high/low lookback levels.",
  },
  sentiment: {
    label: "News Sentiment",
    hint: "Buys on positive news sentiment above the buy threshold and sells below the sell threshold.",
  },
  composite: {
    label: "Composite Strategy",
    hint: "Combines multiple child strategies into a single rule.",
  },
};

function strategyLabel(strategyType: string): string {
  return STRATEGY_META[strategyType]?.label ?? strategyType;
}

function formatParamValue(value: unknown): string {
  if (Array.isArray(value)) {
    const isChildList = value.some(
      (item) =>
        typeof item === "object" &&
        item !== null &&
        ("strategy_type" in item || "strategy_id" in item),
    );
    return value
      .map((item) => {
        if (typeof item === "object" && item !== null) {
          const child = item as {
            strategy_type?: unknown;
            strategy_id?: unknown;
            parameters?: unknown;
          };
          if (typeof child.strategy_type === "string") {
            const inner =
              typeof child.parameters === "object" && child.parameters !== null
                ? formatParamSummary(
                    child.parameters as Record<string, unknown>,
                  )
                : "";
            return inner
              ? `${strategyLabel(child.strategy_type)} (${inner})`
              : strategyLabel(child.strategy_type);
          }
          if (typeof child.strategy_id === "string") {
            return child.strategy_id;
          }
          return JSON.stringify(item);
        }
        return String(item);
      })
      .join(isChildList ? " + " : ", ");
  }
  if (typeof value === "object" && value !== null) {
    return JSON.stringify(value);
  }
  return String(value);
}

function formatParamSummary(parameters: Record<string, unknown>): string {
  const entries = Object.entries(parameters);
  if (entries.length === 0) return "";
  return entries
    .map(([k, v]) => `${k.replaceAll("_", " ")}=${formatParamValue(v)}`)
    .join(", ");
}

function formatDefinitionLabel(item: StrategyDefinitionOption): string {
  const params = formatParamSummary(item.parameters);
  const typeText = strategyLabel(item.strategy_type);
  return params
    ? `${item.name} — ${typeText} (${params}) · v${item.version}`
    : `${item.name} — ${typeText} · v${item.version}`;
}

const BUILTIN_PARAM_DEFAULTS: Record<string, Record<string, string>> = {
  moving_average: { fast_window: "9", slow_window: "21" },
  rsi: { period: "14", oversold: "30", overbought: "70" },
  bollinger_bands: { period: "20", standard_deviations: "2" },
  support_resistance: { lookback: "20" },
  sentiment: {
    buy_threshold: "0.2",
    sell_threshold: "-0.2",
    min_confidence: "0.5",
  },
};

function todayUtcDate(): string {
  return new Date().toISOString().slice(0, 10);
}

function yesterdayUtcDate(): string {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
}

function lastCandleOpen(date: string, timeframe: string): string {
  const nextMidnight = new Date(`${date}T00:00:00.000Z`);
  nextMidnight.setUTCDate(nextMidnight.getUTCDate() + 1);
  return new Date(
    nextMidnight.getTime() - (CANDLE_MINUTES[timeframe] ?? 5) * 60_000,
  ).toISOString();
}

function formatPercent(value: number | null): string {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function formatNumber(value: number | null, digits = 2): string {
  return value === null ? "—" : value.toFixed(digits);
}

function formatMoney(value: number | null): string {
  return value === null
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
      }).format(value);
}

function definitionKey(item: { strategy_id: string; version: number }): string {
  return `${item.strategy_id}:${item.version}`;
}

function defaultParamValues(
  strategyId: string,
  schema: ParameterSchema | undefined,
): Record<string, string> {
  const properties = schema?.properties ?? {};
  const preset = BUILTIN_PARAM_DEFAULTS[strategyId] ?? {};
  const defaults: Record<string, string> = {};
  for (const [key, rule] of Object.entries(properties)) {
    if (preset[key] !== undefined) {
      defaults[key] = preset[key];
    } else if (rule.enum && rule.enum.length > 0) {
      defaults[key] = String(rule.enum[0]);
    } else if (rule.type === "boolean") {
      defaults[key] = "false";
    } else if (rule.minimum !== undefined) {
      defaults[key] = String(rule.minimum);
    } else {
      defaults[key] = "";
    }
  }
  return defaults;
}

function parseParamValues(
  raw: Record<string, string>,
  schema: ParameterSchema | undefined,
): Record<string, unknown> {
  const properties = schema?.properties ?? {};
  const parsed: Record<string, unknown> = {};
  for (const [key, rule] of Object.entries(properties)) {
    const value = (raw[key] ?? "").trim();
    if (!value) continue;
    if (rule.type === "integer") {
      const n = Number(value);
      if (!Number.isInteger(n)) {
        throw new Error(`${key} must be an integer`);
      }
      parsed[key] = n;
    } else if (rule.type === "number") {
      const n = Number(value);
      if (!Number.isFinite(n)) {
        throw new Error(`${key} must be a number`);
      }
      parsed[key] = n;
    } else if (rule.type === "boolean") {
      parsed[key] = value === "true";
    } else {
      parsed[key] = value;
    }
  }
  return parsed;
}

function autoDefinitionName(
  strategyType: string,
  parameters: Record<string, unknown>,
): string {
  const summary = Object.values(parameters).join("/");
  return summary ? `${strategyType} (${summary})` : strategyType;
}

function formatRunError(message: string, endDate: string): string {
  if (message.toLowerCase().includes("missing or unfinished candle")) {
    if (endDate >= todayUtcDate()) {
      return "Missing or unfinished candles: today (UTC) is not finished yet. Click 'Use yesterday (UTC)' or pick a completed past date range.";
    }
    return "Missing or unfinished candles in the selected UTC date range. Try another date range or timeframe where historical candles are complete.";
  }
  return message;
}

export function Backtest({ preset, onPresetConsumed }: BacktestProps) {
  const [mode, setMode] = useState<BacktestMode>("single");
  const [strategySource, setStrategySource] = useState<StrategySource>("saved");
  const [strategies, setStrategies] = useState<RegisteredStrategy[]>([]);
  const [definitions, setDefinitions] = useState<StrategyDefinitionOption[]>(
    [],
  );
  const [selectedKey, setSelectedKey] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [selectedSearchKeys, setSelectedSearchKeys] = useState<string[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  const [newType, setNewType] = useState("");
  const [newName, setNewName] = useState("");
  const [paramInputs, setParamInputs] = useState<Record<string, string>>({});
  const [savingDefinition, setSavingDefinition] = useState(false);
  const [editingDefinition, setEditingDefinition] =
    useState<StrategyDefinitionOption | null>(null);
  const createDraftRef = useRef<{
    type: string;
    name: string;
    parameters: Record<string, string>;
  } | null>(null);
  const editButtonRef = useRef<HTMLButtonElement>(null);
  const definitionNameRef = useRef<HTMLInputElement>(null);
  const restoreEditFocusRef = useRef(false);

  const [symbol, setSymbol] = useState("BTCUSDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [start, setStart] = useState(todayUtcDate);
  const [end, setEnd] = useState(todayUtcDate);
  const [initialEquity, setInitialEquity] = useState("10000");
  const [feesBps, setFeesBps] = useState("10");
  const [slippageBps, setSlippageBps] = useState("5");
  const [seed, setSeed] = useState("42");

  const [maxCandidates, setMaxCandidates] = useState("10");
  const [maxDuration, setMaxDuration] = useState("");
  const [maxNoImprovement, setMaxNoImprovement] = useState("");

  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [candlesError, setCandlesError] = useState<string | null>(null);
  const [trades, setTrades] = useState<StoredTrade[]>([]);
  const [tradesLoading, setTradesLoading] = useState(false);
  const [tradesError, setTradesError] = useState<string | null>(null);
  const [selectedTradeIndex, setSelectedTradeIndex] = useState<number | null>(
    null,
  );

  const [activeSearch, setActiveSearch] = useState<SearchRunStatus | null>(
    null,
  );
  const [searchContext, setSearchContext] = useState<{
    symbol: string;
    timeframe: string;
    datasetStart: string;
    datasetEnd: string;
    initialEquity: number;
    feesBps: number;
    slippageBps: number;
    seed: number | null;
  } | null>(null);
  const [searchEntries, setSearchEntries] = useState<SearchLeaderboardEntry[]>(
    [],
  );
  const [searchLeaderboardError, setSearchLeaderboardError] = useState<
    string | null
  >(null);

  const presetAppliedRef = useRef(false);
  const modeTabsRef = useRef<HTMLDivElement>(null);
  const [modeIndicator, setModeIndicator] = useState({
    left: 0,
    width: 0,
    visible: false,
  });
  const sourceTabsRef = useRef<HTMLDivElement>(null);
  const [sourceIndicator, setSourceIndicator] = useState({
    left: 0,
    width: 0,
    visible: false,
  });

  useLayoutEffect(() => {
    const update = () => {
      const active = modeTabsRef.current?.querySelector<HTMLElement>(
        ".discovery-view-tab.active",
      );
      if (!active) return;
      setModeIndicator({
        left: active.offsetLeft,
        width: active.offsetWidth,
        visible: true,
      });
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [mode]);

  useLayoutEffect(() => {
    if (mode !== "single") return;
    const update = () => {
      const active = sourceTabsRef.current?.querySelector<HTMLElement>(
        ".discovery-view-tab.active",
      );
      if (!active) return;
      setSourceIndicator({
        left: active.offsetLeft,
        width: active.offsetWidth,
        visible: true,
      });
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [mode, strategySource, strategies.length]);

  useEffect(() => {
    if (!dropdownOpen) return;
    function handlePointerDown(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setDropdownOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [dropdownOpen]);

  useEffect(() => {
    if (editingDefinition && strategySource === "builtin") {
      definitionNameRef.current?.focus();
    } else if (restoreEditFocusRef.current && strategySource === "saved") {
      editButtonRef.current?.focus();
      restoreEditFocusRef.current = false;
    }
  }, [editingDefinition, strategySource]);

  useEffect(() => {
    const controller = new AbortController();
    setCatalogLoading(true);
    setCatalogError(null);
    void Promise.allSettled([
      fetch("/api/strategies", { signal: controller.signal }).then((resp) =>
        readJson<{ strategies?: RegisteredStrategy[] }>(resp),
      ),
      fetch("/api/strategy-definitions", { signal: controller.signal }).then(
        (resp) => readJson<{ definitions?: StrategyDefinitionOption[] }>(resp),
      ),
    ])
      .then(([strategiesRes, definitionsRes]) => {
        if (controller.signal.aborted) return;

        if (strategiesRes.status === "fulfilled") {
          const loadedStrategies = strategiesRes.value.strategies ?? [];
          setStrategies(loadedStrategies);
          if (loadedStrategies.length > 0) {
            const first = loadedStrategies[0];
            setNewType((current) => current || first.id);
            setParamInputs((current) =>
              Object.keys(current).length > 0
                ? current
                : defaultParamValues(first.id, first.parameter_schema),
            );
            if (!presetAppliedRef.current) {
              setStrategySource("builtin");
            }
          }
        }

        if (definitionsRes.status === "fulfilled") {
          const list = definitionsRes.value.definitions ?? [];
          setDefinitions(list);
          if (list.length > 0) {
            setSelectedKey((current) =>
              current && list.some((d) => definitionKey(d) === current)
                ? current
                : definitionKey(list[0]),
            );
          }
        } else {
          setCatalogError(
            definitionsRes.reason instanceof Error
              ? definitionsRes.reason.message
              : "Unable to load strategy definitions",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setCatalogLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!preset) return;
    presetAppliedRef.current = true;
    setMode("single");
    setStrategySource("saved");
    setSymbol(preset.symbol);
    setTimeframe(preset.timeframe);
    setStart(preset.start.slice(0, 10));
    setEnd(preset.end.slice(0, 10));
    setSelectedKey(`${preset.strategyDefinitionId}:${preset.strategyVersion}`);
    if (preset.initialEquity !== undefined) {
      setInitialEquity(String(preset.initialEquity));
    }
    if (preset.feesBps !== undefined) {
      setFeesBps(String(preset.feesBps));
    }
    if (preset.slippageBps !== undefined) {
      setSlippageBps(String(preset.slippageBps));
    }
    if (preset.seed !== undefined) {
      setSeed(preset.seed === null ? "" : String(preset.seed));
    }
    onPresetConsumed?.();
  }, [preset, onPresetConsumed]);

  const hasResult = result !== null;
  const resultId = result?.id ?? null;
  const resultSymbol = result?.symbol ?? null;
  const resultTimeframe = result?.timeframe ?? null;
  const resultStart = result?.datasetStart ?? null;
  const resultEnd = result?.datasetEnd ?? null;

  useEffect(() => {
    if (
      !hasResult ||
      !resultSymbol ||
      !resultTimeframe ||
      !resultStart ||
      !resultEnd
    ) {
      return;
    }
    const controller = new AbortController();
    setCandlesError(null);
    if (resultId) {
      setTradesLoading(true);
      setTradesError(null);
    }

    const candleParams = new URLSearchParams({
      symbol: resultSymbol,
      timeframe: resultTimeframe,
      start: resultStart,
      end: resultEnd,
    });

    const tradesPromise = resultId
      ? fetch(`/api/experiments/${encodeURIComponent(resultId)}/trades`, {
          signal: controller.signal,
        }).then(readJson<StoredTrade[]>)
      : Promise.resolve<StoredTrade[] | null>(null);

    void Promise.allSettled([
      tradesPromise,
      fetch(`/api/candles?${candleParams}`, {
        signal: controller.signal,
      }).then(readJson<unknown[]>),
    ])
      .then(([tradesResult, candlesResult]) => {
        if (controller.signal.aborted) return;
        if (resultId) {
          if (tradesResult.status === "fulfilled") {
            const rows = Array.isArray(tradesResult.value)
              ? tradesResult.value
              : [];
            setTrades(rows);
            setSelectedTradeIndex(rows.length > 0 ? 0 : null);
          } else {
            setTrades([]);
            setSelectedTradeIndex(null);
            setTradesError(
              tradesResult.reason instanceof Error
                ? tradesResult.reason.message
                : "Unable to load trades",
            );
          }
        }
        if (candlesResult.status === "fulfilled") {
          const normalized = Array.isArray(candlesResult.value)
            ? candlesResult.value
                .map((row) => normalizeCandle(row))
                .filter(
                  (row): row is Candle =>
                    row !== null &&
                    row.symbol === resultSymbol &&
                    row.timeframe === resultTimeframe,
                )
            : [];
          setCandles(normalized);
        } else {
          setCandles([]);
          setCandlesError(
            candlesResult.reason instanceof Error
              ? candlesResult.reason.message
              : "Unable to load chart candles",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && resultId) setTradesLoading(false);
      });
    return () => controller.abort();
  }, [
    hasResult,
    resultId,
    resultSymbol,
    resultTimeframe,
    resultStart,
    resultEnd,
  ]);

  const loadSearchLeaderboard = useCallback(
    async (
      ctx: {
        symbol: string;
        timeframe: string;
        datasetStart: string;
        datasetEnd: string;
      },
      signal?: AbortSignal,
    ) => {
      try {
        const params = new URLSearchParams({
          symbol: ctx.symbol,
          timeframe: ctx.timeframe,
          start: ctx.datasetStart,
          end: ctx.datasetEnd,
        });
        const resp = await fetch(`/api/leaderboard?${params}`, {
          signal,
          cache: "no-store",
        });
        const rows = await readJson<SearchLeaderboardEntry[]>(resp);
        if (signal?.aborted) return;
        setSearchEntries(Array.isArray(rows) ? rows : []);
        setSearchLeaderboardError(null);
      } catch (cause) {
        if (signal?.aborted) return;
        setSearchLeaderboardError(
          cause instanceof Error
            ? cause.message
            : "Unable to load ranked results",
        );
      }
    },
    [],
  );

  const activeSearchId = activeSearch?.id ?? null;
  const activeSearchStatus = activeSearch?.state ?? null;
  useEffect(() => {
    if (
      !activeSearchId ||
      (activeSearchStatus !== "queued" &&
        activeSearchStatus !== "running" &&
        activeSearchStatus !== "pause_requested")
    ) {
      return;
    }
    const controller = new AbortController();
    const timer = setInterval(async () => {
      try {
        const response = await fetch(
          `/api/search-runs/${encodeURIComponent(activeSearchId)}`,
          { signal: controller.signal },
        );
        if (!response.ok || controller.signal.aborted) return;
        const next = (await response.json()) as SearchRunStatus;
        if (controller.signal.aborted) return;
        setActiveSearch(next);
        if (searchContext) {
          void loadSearchLeaderboard(searchContext, controller.signal);
        }
      } catch {
        // Keep polling on transient errors.
      }
    }, 1500);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [
    activeSearchId,
    activeSearchStatus,
    loadSearchLeaderboard,
    searchContext,
  ]);

  const selectedStrategy = strategies.find((s) => s.id === newType);
  const selectedDefinition = definitions.find(
    (d) => definitionKey(d) === selectedKey,
  );
  const selectedSearchDefinitions = definitions.filter((d) =>
    selectedSearchKeys.includes(definitionKey(d)),
  );
  const distinctSearchIds = new Set(
    selectedSearchDefinitions.map((d) => d.strategy_id),
  );
  const hasStopCondition =
    Boolean(maxCandidates.trim()) ||
    Boolean(maxDuration.trim()) ||
    Boolean(maxNoImprovement.trim());
  const selectedTrade =
    selectedTradeIndex !== null ? (trades[selectedTradeIndex] ?? null) : null;

  function handleTypeChange(nextType: string) {
    setNewType(nextType);
    const schema = strategies.find((s) => s.id === nextType)?.parameter_schema;
    setParamInputs(defaultParamValues(nextType, schema));
    setRunError(null);
  }

  function toggleSearchSelection(item: StrategyDefinitionOption) {
    const key = definitionKey(item);
    setSelectedSearchKeys((current) =>
      current.includes(key)
        ? current.filter((k) => k !== key)
        : [...current, key],
    );
  }

  function finishEditingDefinition() {
    const draft = createDraftRef.current;
    if (draft) {
      setNewType(draft.type);
      setNewName(draft.name);
      setParamInputs(draft.parameters);
    }
    createDraftRef.current = null;
    setEditingDefinition(null);
    setStrategySource("saved");
    setRunError(null);
    restoreEditFocusRef.current = true;
  }

  async function saveBuiltinDefinition(
    explicitName?: string,
  ): Promise<StrategyDefinitionOption> {
    if (!newType) {
      throw new Error("Select a strategy type first.");
    }
    const parameters = parseParamValues(
      paramInputs,
      selectedStrategy?.parameter_schema,
    );
    const name =
      (explicitName ?? newName).trim() ||
      autoDefinitionName(newType, parameters);

    const response = await fetch("/api/strategy-definitions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        strategy_type: newType,
        name,
        parameters,
        ...(editingDefinition && {
          strategy_id: editingDefinition.strategy_id,
        }),
        ...(editingDefinition?.category && {
          category: editingDefinition.category,
        }),
      }),
    });
    const created = await readJson<StrategyDefinitionOption>(response);
    setDefinitions((current) => [created, ...current]);
    if (editingDefinition) {
      finishEditingDefinition();
    } else {
      const key = definitionKey(created);
      setSelectedKey(key);
      setSelectedSearchKeys((current) =>
        current.includes(key) ? current : [...current, key],
      );
      setNewName("");
    }
    return created;
  }

  async function handleSaveDefinitionClick() {
    setSavingDefinition(true);
    setRunError(null);
    try {
      await saveBuiltinDefinition();
    } catch (cause) {
      setRunError(
        cause instanceof Error
          ? cause.message
          : "Unable to save strategy definition",
      );
    } finally {
      setSavingDefinition(false);
    }
  }

  async function handleRunBacktest(event: React.FormEvent) {
    event.preventDefault();
    if (!start || !end || start > end) {
      setRunError("Choose a valid start and end date.");
      return;
    }

    setRunning(true);
    setRunError(null);

    try {
      const datasetStart = new Date(`${start}T00:00:00.000Z`).toISOString();
      const datasetEnd = lastCandleOpen(end, timeframe);
      const equityNum = Number(initialEquity);
      const feesNum = Number(feesBps);
      const slippageNum = Number(slippageBps);
      const seedNum = seed.trim() ? Number(seed) : null;

      if (strategySource === "builtin") {
        if (!newType) {
          setRunError("Select a strategy type first.");
          return;
        }
        const parameters = parseParamValues(
          paramInputs,
          selectedStrategy?.parameter_schema,
        );
        const response = await fetch("/api/experiments", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            symbol,
            timeframe,
            start: datasetStart,
            end: datasetEnd,
            strategy_type: newType,
            parameters,
            persist: false,
            initial_equity: equityNum,
            fees_bps: feesNum,
            slippage_bps: slippageNum,
            seed: seedNum,
          }),
        });
        const created = await readJson<BacktestRunResponse>(response);
        const inlineTrades = Array.isArray(created.trades)
          ? created.trades
          : [];
        setTrades(inlineTrades);
        setCandles([]);
        setSelectedTradeIndex(inlineTrades.length > 0 ? 0 : null);
        setResult({
          id: null,
          symbol,
          timeframe,
          datasetStart,
          datasetEnd,
          datasetHash: created.dataset_hash,
          strategyDefinitionId: null,
          strategyVersion: null,
          strategyName: newName.trim() || newType,
          parameters,
          initialEquity: equityNum,
          feesBps: feesNum,
          slippageBps: slippageNum,
          seed: seedNum,
          metrics: created.metrics,
        });
        return;
      }

      if (!selectedDefinition) {
        setRunError("Select a strategy definition first.");
        return;
      }

      const response = await fetch("/api/experiments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol,
          timeframe,
          start: datasetStart,
          end: datasetEnd,
          strategy_definition_id: selectedDefinition.strategy_id,
          strategy_version: selectedDefinition.version,
          initial_equity: equityNum,
          fees_bps: feesNum,
          slippage_bps: slippageNum,
          seed: seedNum,
        }),
      });
      const created = await readJson<BacktestRunResponse>(response);
      setTrades([]);
      setCandles([]);
      setSelectedTradeIndex(null);
      setResult({
        id: created.id,
        symbol,
        timeframe,
        datasetStart,
        datasetEnd,
        datasetHash: created.dataset_hash,
        strategyDefinitionId: selectedDefinition.strategy_id,
        strategyVersion: selectedDefinition.version,
        strategyName: selectedDefinition.name,
        parameters: selectedDefinition.parameters,
        initialEquity: equityNum,
        feesBps: feesNum,
        slippageBps: slippageNum,
        seed: seedNum,
        metrics: created.metrics,
      });
    } catch (cause) {
      setRunError(
        formatRunError(
          cause instanceof Error ? cause.message : "Backtest request failed",
          end,
        ),
      );
    } finally {
      setRunning(false);
    }
  }

  async function handleRunSearch(event: React.FormEvent) {
    event.preventDefault();
    if (distinctSearchIds.size < 2 || !hasStopCondition) {
      setRunError(
        "Select at least 2 distinct strategy definitions and one stop condition.",
      );
      return;
    }
    if (!start || !end || start > end) {
      setRunError("Choose a valid start and end date.");
      return;
    }
    setRunning(true);
    setRunError(null);

    const datasetStart = new Date(`${start}T00:00:00.000Z`).toISOString();
    const datasetEnd = lastCandleOpen(end, timeframe);
    const equityNum = Number(initialEquity);
    const feesNum = Number(feesBps);
    const slippageNum = Number(slippageBps);
    const seedNum = Number(seed || 42);

    try {
      const response = await fetch("/api/search-runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_versions: selectedSearchDefinitions.map((d) => ({
            strategy_id: d.strategy_id,
            version: d.version,
          })),
          symbol,
          timeframe,
          start: datasetStart,
          end: datasetEnd,
          seed: seedNum,
          initial_equity: equityNum,
          fees_bps: feesNum,
          slippage_bps: slippageNum,
          max_candidates: maxCandidates.trim() ? Number(maxCandidates) : null,
          max_duration_seconds: maxDuration.trim() ? Number(maxDuration) : null,
          max_no_improvement: maxNoImprovement.trim()
            ? Number(maxNoImprovement)
            : null,
        }),
      });
      const created = await readJson<SearchRunStatus>(response);
      const nextCtx = {
        symbol,
        timeframe,
        datasetStart,
        datasetEnd,
        initialEquity: equityNum,
        feesBps: feesNum,
        slippageBps: slippageNum,
        seed: seedNum,
      };
      setActiveSearch(created);
      setSearchContext(nextCtx);
      void loadSearchLeaderboard(nextCtx);
    } catch (cause) {
      setRunError(
        formatRunError(
          cause instanceof Error ? cause.message : "Search run request failed",
          end,
        ),
      );
    } finally {
      setRunning(false);
    }
  }

  async function handlePauseResume(action: "pause" | "resume") {
    if (!activeSearch) return;
    setRunError(null);
    try {
      const response = await fetch(
        `/api/search-runs/${encodeURIComponent(activeSearch.id)}/${action}`,
        { method: "POST" },
      );
      const updated = await readJson<SearchRunStatus>(response);
      setActiveSearch(updated);
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : `Unable to ${action} run`,
      );
    }
  }

  function inspectSearchResult(entry: SearchLeaderboardEntry) {
    setTrades([]);
    setCandles([]);
    setSelectedTradeIndex(null);
    setResult({
      id: entry.experiment_id,
      symbol: entry.symbol,
      timeframe: entry.timeframe,
      datasetStart: entry.dataset_start,
      datasetEnd: entry.dataset_end,
      datasetHash: entry.dataset_hash,
      strategyDefinitionId: entry.strategy_definition_id,
      strategyVersion: entry.strategy_version,
      strategyName: entry.strategy_definition_id,
      parameters: entry.parameters,
      initialEquity: searchContext?.initialEquity ?? Number(initialEquity),
      feesBps: searchContext?.feesBps ?? Number(feesBps),
      slippageBps: searchContext?.slippageBps ?? Number(slippageBps),
      seed: searchContext?.seed ?? (seed.trim() ? Number(seed) : null),
      metrics: entry.metrics,
    });
  }

  function applyYesterdayRange() {
    const yesterday = yesterdayUtcDate();
    setStart(yesterday);
    setEnd(yesterday);
  }

  const yesterdayDate = yesterdayUtcDate();
  const isYesterdayApplied = start === yesterdayDate && end === yesterdayDate;

  return (
    <main className="content backtest-content">
      <div className="discovery-heading">
        <div>
          <h1>Backtest</h1>
          <p className="discovery-description">
            Configure a built-in or saved strategy, run a single simulation or
            batch search, and inspect metrics and trades in place.
          </p>
        </div>
        <div className="discovery-actions">
          <div
            ref={modeTabsRef}
            className="discovery-view-tabs"
            role="tablist"
            aria-label="Backtest mode"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === "single"}
              className={`discovery-view-tab ${mode === "single" ? "active" : ""}`}
              onClick={() => {
                setMode("single");
                setRunError(null);
              }}
            >
              Single backtest
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "search"}
              className={`discovery-view-tab ${mode === "search" ? "active" : ""}`}
              onClick={() => {
                setMode("search");
                setRunError(null);
              }}
            >
              Batch search
            </button>
            <span
              className="tab-indicator"
              aria-hidden="true"
              style={{
                width: `${modeIndicator.width}px`,
                transform: `translateX(${modeIndicator.left}px)`,
                opacity: modeIndicator.visible ? 1 : 0,
              }}
            />
          </div>
          <Button
            type="button"
            variant={isYesterdayApplied ? "ink" : "default"}
            aria-pressed={isYesterdayApplied}
            onClick={applyYesterdayRange}
          >
            {isYesterdayApplied
              ? "Yesterday (UTC) applied ✓"
              : "Use yesterday (UTC)"}
          </Button>
        </div>
      </div>

      {catalogError && (
        <p className="discovery-error" role="alert">
          {catalogError}
        </p>
      )}

      <form
        className="backtest-controls"
        onSubmit={mode === "single" ? handleRunBacktest : handleRunSearch}
      >
        <fieldset className="backtest-section backtest-section-strategy">
          <legend className="backtest-section-title">
            {mode === "single" ? "Strategy" : "Strategy pool & stop conditions"}
          </legend>

          {mode === "single" ? (
            <div key="single" className="backtest-panel-enter">
              <div className="backtest-source-bar">
                <div
                  ref={sourceTabsRef}
                  className="discovery-view-tabs"
                  role="tablist"
                  aria-label="Strategy source"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={strategySource === "builtin"}
                    className={`discovery-view-tab ${strategySource === "builtin" ? "active" : ""}`}
                    disabled={strategies.length === 0}
                    onClick={() => setStrategySource("builtin")}
                  >
                    Built-in strategy
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={strategySource === "saved"}
                    className={`discovery-view-tab ${strategySource === "saved" ? "active" : ""}`}
                    disabled={editingDefinition !== null}
                    onClick={() => setStrategySource("saved")}
                  >
                    Saved definition
                  </button>
                  <span
                    className="tab-indicator"
                    aria-hidden="true"
                    style={{
                      width: `${sourceIndicator.width}px`,
                      transform: `translateX(${sourceIndicator.left}px)`,
                      opacity: sourceIndicator.visible ? 1 : 0,
                    }}
                  />
                </div>
                {!catalogLoading &&
                  definitions.length === 0 &&
                  strategies.length === 0 &&
                  !catalogError && (
                    <span className="muted-meta">
                      No saved strategy definitions yet.
                    </span>
                  )}
              </div>

              {strategySource === "saved" ? (
                <div
                  key="saved"
                  className="backtest-field-grid backtest-panel-enter"
                >
                  <div className="backtest-dropdown-field" ref={dropdownRef}>
                    <span
                      id="strategy-definition-label"
                      className="backtest-field-label"
                    >
                      Strategy definition
                    </span>
                    <div className="backtest-dropdown">
                      <button
                        type="button"
                        className="backtest-dropdown-trigger"
                        aria-labelledby="strategy-definition-label"
                        aria-haspopup="listbox"
                        aria-expanded={dropdownOpen}
                        disabled={definitions.length === 0}
                        onClick={() => setDropdownOpen((open) => !open)}
                      >
                        <span className="backtest-dropdown-value">
                          {selectedDefinition
                            ? formatDefinitionLabel(selectedDefinition)
                            : "No saved definitions"}
                        </span>
                        <ChevronDown
                          className="h-3.5 w-3.5 shrink-0 text-[var(--text-2)]"
                          aria-hidden="true"
                        />
                      </button>
                      {dropdownOpen && definitions.length > 0 && (
                        <ul
                          role="listbox"
                          aria-label="Strategy definitions"
                          className="backtest-dropdown-menu"
                        >
                          {definitions.map((item) => {
                            const key = definitionKey(item);
                            const isSelected = key === selectedKey;
                            return (
                              <li key={key} role="presentation">
                                <button
                                  type="button"
                                  role="option"
                                  aria-selected={isSelected}
                                  className={`backtest-dropdown-option ${isSelected ? "selected" : ""}`}
                                  onClick={() => {
                                    setSelectedKey(key);
                                    setDropdownOpen(false);
                                  }}
                                >
                                  {formatDefinitionLabel(item)}
                                </button>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                    </div>
                  </div>
                  {selectedDefinition &&
                    strategies.some(
                      (strategy) =>
                        strategy.id === selectedDefinition.strategy_type,
                    ) && (
                      <Button
                        ref={editButtonRef}
                        type="button"
                        size="sm"
                        aria-label={`Edit ${selectedDefinition.name} v${selectedDefinition.version}`}
                        onClick={() => {
                          createDraftRef.current = {
                            type: newType,
                            name: newName,
                            parameters: paramInputs,
                          };
                          setEditingDefinition(selectedDefinition);
                          setNewType(selectedDefinition.strategy_type);
                          setNewName(selectedDefinition.name);
                          setParamInputs(
                            Object.fromEntries(
                              Object.entries(selectedDefinition.parameters).map(
                                ([key, value]) => [key, String(value)],
                              ),
                            ),
                          );
                          setRunError(null);
                          setStrategySource("builtin");
                        }}
                      >
                        Edit
                      </Button>
                    )}
                </div>
              ) : (
                <div key="builtin" className="backtest-panel-enter">
                  <div className="backtest-field-grid">
                    <label>
                      Strategy type
                      <Select
                        value={newType}
                        onChange={(e) => handleTypeChange(e.target.value)}
                        disabled={
                          editingDefinition !== null || savingDefinition
                        }
                      >
                        {strategies.map((s) => (
                          <option key={s.id} value={s.id}>
                            {strategyLabel(s.id)}
                          </option>
                        ))}
                      </Select>
                    </label>
                    {Object.entries(
                      selectedStrategy?.parameter_schema?.properties ?? {},
                    ).map(([paramName, rule]) => (
                      <label key={paramName}>
                        {paramName}
                        {rule.enum ? (
                          <Select
                            value={paramInputs[paramName] ?? ""}
                            onChange={(e) =>
                              setParamInputs((current) => ({
                                ...current,
                                [paramName]: e.target.value,
                              }))
                            }
                          >
                            {rule.enum.map((opt) => (
                              <option key={String(opt)} value={String(opt)}>
                                {String(opt)}
                              </option>
                            ))}
                          </Select>
                        ) : (
                          <Input
                            type={
                              rule.type === "integer" || rule.type === "number"
                                ? "number"
                                : "text"
                            }
                            min={rule.minimum}
                            max={rule.maximum}
                            step={rule.type === "number" ? "any" : 1}
                            value={paramInputs[paramName] ?? ""}
                            onChange={(e) =>
                              setParamInputs((current) => ({
                                ...current,
                                [paramName]: e.target.value,
                              }))
                            }
                          />
                        )}
                      </label>
                    ))}
                    <label>
                      Definition name
                      <Input
                        ref={definitionNameRef}
                        type="text"
                        placeholder="Optional preset name"
                        value={newName}
                        onChange={(e) => setNewName(e.target.value)}
                      />
                    </label>
                  </div>
                  {STRATEGY_META[newType]?.hint && (
                    <p className="muted-meta">{STRATEGY_META[newType].hint}</p>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div
              key="search"
              className="backtest-search-top-grid backtest-panel-enter"
            >
              <div className="backtest-search-pool">
                <span className="metric-label">
                  Select 2+ distinct strategy definitions (
                  {distinctSearchIds.size} distinct selected)
                </span>
                {definitions.length === 0 ? (
                  <p className="muted-meta">
                    No saved definitions yet. Switch to Built-in strategy to
                    save at least two definitions.
                  </p>
                ) : (
                  <div className="backtest-definition-list">
                    {definitions.map((item) => {
                      const key = definitionKey(item);
                      const checked = selectedSearchKeys.includes(key);
                      return (
                        <label key={key} className="backtest-definition-chip">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleSearchSelection(item)}
                          />
                          <span>{formatDefinitionLabel(item)}</span>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="backtest-field-grid">
                <label>
                  Max candidates
                  <Input
                    type="number"
                    min={1}
                    value={maxCandidates}
                    onChange={(e) => setMaxCandidates(e.target.value)}
                  />
                </label>
                <label>
                  Max duration (s)
                  <Input
                    type="number"
                    min={1}
                    value={maxDuration}
                    onChange={(e) => setMaxDuration(e.target.value)}
                  />
                </label>
                <label>
                  Max no improvement
                  <Input
                    type="number"
                    min={1}
                    value={maxNoImprovement}
                    onChange={(e) => setMaxNoImprovement(e.target.value)}
                  />
                </label>
              </div>
            </div>
          )}
        </fieldset>

        <div className="backtest-sections-grid">
          <fieldset className="backtest-section">
            <legend className="backtest-section-title">
              Market &amp; window
            </legend>
            <div className="backtest-field-grid">
              <label>
                Symbol
                <Select
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value)}
                >
                  <option>BTCUSDT</option>
                  <option>ETHUSDT</option>
                </Select>
              </label>
              <label>
                Timeframe
                <Select
                  value={timeframe}
                  onChange={(e) => setTimeframe(e.target.value)}
                >
                  <option>5m</option>
                  <option>15m</option>
                  <option>1h</option>
                  <option>4h</option>
                </Select>
              </label>
              <label>
                From
                <Input
                  type="date"
                  value={start}
                  max={end}
                  onChange={(e) => setStart(e.target.value)}
                />
              </label>
              <label>
                To
                <Input
                  type="date"
                  value={end}
                  min={start}
                  onChange={(e) => setEnd(e.target.value)}
                />
              </label>
            </div>
          </fieldset>

          <fieldset className="backtest-section">
            <legend className="backtest-section-title">Execution</legend>
            <div className="backtest-field-grid">
              <label>
                Initial equity
                <Input
                  type="number"
                  min={1}
                  value={initialEquity}
                  onChange={(e) => setInitialEquity(e.target.value)}
                />
              </label>
              <label>
                Fees (bps)
                <Input
                  type="number"
                  min={0}
                  value={feesBps}
                  onChange={(e) => setFeesBps(e.target.value)}
                />
              </label>
              <label>
                Slippage (bps)
                <Input
                  type="number"
                  min={0}
                  value={slippageBps}
                  onChange={(e) => setSlippageBps(e.target.value)}
                />
              </label>
              <label>
                Seed
                <Input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(e.target.value)}
                />
              </label>
            </div>
          </fieldset>
        </div>

        <div className="backtest-form-actions">
          {mode === "single" ? (
            <>
              {strategySource === "builtin" && (
                <Button
                  type="button"
                  disabled={savingDefinition || !newType}
                  onClick={handleSaveDefinitionClick}
                >
                  {savingDefinition
                    ? "Saving…"
                    : editingDefinition
                      ? "Save new version"
                      : "Save strategy"}
                </Button>
              )}
              {editingDefinition && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={savingDefinition}
                  onClick={finishEditingDefinition}
                >
                  Cancel edit
                </Button>
              )}
              <Button
                type="submit"
                variant="ink"
                className="backtest-submit"
                disabled={
                  running ||
                  (strategySource === "saved" ? !selectedDefinition : !newType)
                }
              >
                {running ? "Running…" : "Run backtest"}
              </Button>
            </>
          ) : (
            <Button
              type="submit"
              variant="ink"
              className="backtest-submit"
              disabled={
                running || distinctSearchIds.size < 2 || !hasStopCondition
              }
            >
              {running ? "Starting…" : "Run search"}
            </Button>
          )}
        </div>
      </form>

      {runError && (
        <p className="discovery-error" role="alert">
          {runError}
        </p>
      )}

      {mode === "search" && activeSearch && (
        <section
          className="experiment-details backtest-search-panel"
          aria-label="Search run status"
        >
          <div className="details-heading">
            <div className="discovery-actions">
              <h2>Search run</h2>
              <Badge>{activeSearch.state}</Badge>
            </div>
            <div className="discovery-actions">
              {(activeSearch.state === "queued" ||
                activeSearch.state === "running") && (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => handlePauseResume("pause")}
                >
                  Pause
                </Button>
              )}
              {activeSearch.state === "paused" && (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => handlePauseResume("resume")}
                >
                  Resume
                </Button>
              )}
              {searchContext && (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => loadSearchLeaderboard(searchContext)}
                >
                  Refresh results
                </Button>
              )}
            </div>
          </div>

          <dl className="evidence-list">
            <div>
              <dt>Run ID</dt>
              <dd className="mono">{activeSearch.id}</dd>
            </div>
            <div>
              <dt>Tested</dt>
              <dd className="mono">{activeSearch.tested}</dd>
            </div>
            <div>
              <dt>Current candidate</dt>
              <dd className="mono">{activeSearch.current_candidate ?? "—"}</dd>
            </div>
            <div>
              <dt>Failed</dt>
              <dd className="mono">{activeSearch.failure_count}</dd>
            </div>
            {activeSearch.stop_reason && (
              <div>
                <dt>Stop reason</dt>
                <dd className="mono">{activeSearch.stop_reason}</dd>
              </div>
            )}
          </dl>

          {searchLeaderboardError && (
            <p className="discovery-error" role="alert">
              {searchLeaderboardError}
            </p>
          )}

          {searchEntries.length > 0 && (
            <div className="leaderboard-scroll">
              <Table className="leaderboard-table">
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">Rank</TableHead>
                    <TableHead scope="col">Strategy</TableHead>
                    <TableHead scope="col">Score</TableHead>
                    <TableHead scope="col">Total return</TableHead>
                    <TableHead scope="col">Max DD</TableHead>
                    <TableHead scope="col">Trades</TableHead>
                    <TableHead scope="col">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {searchEntries.map((entry) => (
                    <TableRow
                      key={entry.experiment_id}
                      className={
                        result?.id === entry.experiment_id ? "selected-row" : ""
                      }
                    >
                      <TableCell>{entry.rank}</TableCell>
                      <TableCell className="mono">
                        {entry.strategy_definition_id} · v
                        {entry.strategy_version}
                      </TableCell>
                      <TableCell>{formatNumber(entry.score, 1)}</TableCell>
                      <TableCell>
                        {formatPercent(entry.metrics.total_return)}
                      </TableCell>
                      <TableCell>
                        {formatPercent(entry.metrics.max_drawdown)}
                      </TableCell>
                      <TableCell>{entry.metrics.trade_count ?? "—"}</TableCell>
                      <TableCell>
                        <Button
                          type="button"
                          size="sm"
                          onClick={() => inspectSearchResult(entry)}
                        >
                          Inspect chart
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </section>
      )}

      <section className="metric-tiles" aria-label="Backtest metrics">
        <div className="metric-tile">
          <span className="metric-label">Total return</span>
          <strong
            className={`metric-value ${
              result
                ? (result.metrics.total_return ?? 0) >= 0
                  ? "pos-text"
                  : "neg-text"
                : ""
            }`}
          >
            {formatPercent(result?.metrics.total_return ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Net P/L</span>
          <strong
            className={`metric-value ${
              result
                ? (result.metrics.net_pnl ?? 0) >= 0
                  ? "pos-text"
                  : "neg-text"
                : ""
            }`}
          >
            {formatMoney(result?.metrics.net_pnl ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Win rate</span>
          <strong
            className={`metric-value ${
              result && result.metrics.win_rate !== null
                ? result.metrics.win_rate >= 0.5
                  ? "pos-text"
                  : "neg-text"
                : ""
            }`}
          >
            {formatPercent(result?.metrics.win_rate ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Max drawdown</span>
          <strong
            className={`metric-value ${
              result && result.metrics.max_drawdown ? "neg-text" : ""
            }`}
          >
            {formatPercent(result?.metrics.max_drawdown ?? null)}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Trades</span>
          <strong className="metric-value">
            {result?.metrics.trade_count ?? "—"}
          </strong>
        </div>
        <div className="metric-tile">
          <span className="metric-label">Sharpe ratio</span>
          <strong className="metric-value">
            {formatNumber(result?.metrics.sharpe_ratio ?? null)}
          </strong>
        </div>
      </section>

      <div className="backtest-split">
        <section
          className="experiment-details backtest-summary-pane"
          aria-label="Backtest chart and provenance"
        >
          <div className="details-heading">
            <h2>
              {result
                ? `${result.symbol} ${result.timeframe} · ${result.strategyName} ${result.strategyVersion !== null ? `(v${result.strategyVersion})` : "(preview · not saved)"}`
                : `${symbol} ${timeframe} · Ready to simulate`}
            </h2>
            {result && (
              <span className="muted-meta mono">{candles.length} candles</span>
            )}
          </div>
          {candlesError && (
            <p className="discovery-error" role="alert">
              {candlesError}
            </p>
          )}
          <ExperimentChart
            candles={candles}
            selectedTrade={selectedTrade}
            ariaLabel="Backtest price chart"
          />
          {selectedTrade && (
            <div className="backtest-chart-footer mono">
              <span>
                {selectedTrade.side.toUpperCase()} · Entry{" "}
                {formatNumber(selectedTrade.entry_price)} · Exit{" "}
                {formatNumber(selectedTrade.exit_price)} ·{" "}
                {formatMoney(selectedTrade.pnl)}
              </span>
              {result && (
                <span>
                  Fees {result.feesBps} bps · Slippage {result.slippageBps} bps
                </span>
              )}
            </div>
          )}
          {result && (
            <dl className="evidence-list">
              <div>
                <dt>Experiment ID</dt>
                <dd className="mono">{result.id ?? "Not saved"}</dd>
              </div>
              <div>
                <dt>Dataset hash</dt>
                <dd className="mono">{result.datasetHash}</dd>
              </div>
              <div>
                <dt>Parameters</dt>
                <dd className="mono">{JSON.stringify(result.parameters)}</dd>
              </div>
            </dl>
          )}
        </section>

        <section
          className="experiment-details backtest-trades-pane"
          aria-label="Backtest trades"
        >
          <div className="details-heading">
            <h2>
              Trades <span className="muted-meta">{trades.length} trades</span>
            </h2>
            <span className="muted-meta mono">
              Profit factor{" "}
              {formatNumber(result?.metrics.profit_factor ?? null)}
            </span>
          </div>

          {tradesLoading && <p className="muted-meta">Loading trades…</p>}
          {tradesError && (
            <p className="discovery-error" role="alert">
              {tradesError}
            </p>
          )}
          {!tradesLoading && !tradesError && (
            <div className="leaderboard-scroll">
              <Table className="leaderboard-table">
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">#</TableHead>
                    <TableHead scope="col">Side</TableHead>
                    <TableHead scope="col">Entry</TableHead>
                    <TableHead scope="col">Exit</TableHead>
                    <TableHead scope="col">P/L</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {trades.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={5} className="empty-cell">
                        {result
                          ? "No closed trades in this simulation window."
                          : "Run a backtest to inspect simulated trades."}
                      </TableCell>
                    </TableRow>
                  ) : (
                    trades.map((trade, index) => (
                      <TableRow
                        key={`${trade.entry_time}-${index}`}
                        className={
                          index === selectedTradeIndex ? "selected-row" : ""
                        }
                        onClick={() => setSelectedTradeIndex(index)}
                      >
                        <TableCell>
                          <button
                            type="button"
                            className="experiment-select"
                            aria-pressed={index === selectedTradeIndex}
                            aria-label={`Select trade ${index + 1}`}
                            onClick={() => setSelectedTradeIndex(index)}
                          >
                            {index + 1}
                          </button>
                        </TableCell>
                        <TableCell
                          className={
                            trade.side === "long" ? "pos-text" : "neg-text"
                          }
                        >
                          {trade.side}
                        </TableCell>
                        <TableCell>
                          {new Date(trade.entry_time).toLocaleString("en-US", {
                            timeZone: "UTC",
                          })}{" "}
                          UTC · {formatNumber(trade.entry_price)}
                        </TableCell>
                        <TableCell>
                          {new Date(trade.exit_time).toLocaleString("en-US", {
                            timeZone: "UTC",
                          })}{" "}
                          UTC · {formatNumber(trade.exit_price)}
                        </TableCell>
                        <TableCell
                          className={
                            trade.pnl > 0
                              ? "pos-text"
                              : trade.pnl < 0
                                ? "neg-text"
                                : ""
                          }
                        >
                          {formatMoney(trade.pnl)}
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
