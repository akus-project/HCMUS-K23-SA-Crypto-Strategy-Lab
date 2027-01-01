import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { readJson } from "../api";
import { researchFetch as fetch } from "../syntheticAuth";

import {
  isSupportedSymbol,
  isSupportedTimeframe,
} from "../market/chartContext";
import {
  normalizeCandle,
  type Candle,
  type SelectedTrade,
  type StoredTrade,
} from "../market/marketData";
import type { TraceIdentity } from "../market/traceData";
import type { BacktestPreset } from "./Backtest";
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

type SortMetric =
  "score" | "total_return" | "win_rate" | "max_drawdown" | "sharpe_ratio";

type Metrics = Record<SortMetric, number | null> & {
  net_pnl: number | null;
  trade_count: number | null;
  profit_factor: number | null;
};

type LeaderboardEntry = {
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
  completed_at: string;
  score: number;
  metrics: Metrics;
};

type RangeExperimentEntry = {
  experiment_id: string;
  symbol: string;
  timeframe: string;
  dataset_start: string;
  dataset_end: string;
  strategy_definition_id: string;
  strategy_version: number;
  metrics: Partial<Metrics>;
  completed_at: string;
};

type ExperimentDetails = {
  id: string;
  inputs: {
    symbol: string;
    timeframe: string;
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
  };
};

const DEFAULT_START = "2026-11-01";
const DEFAULT_END = "2026-12-31";
const CANDLE_MINUTES: Record<string, number> = {
  "5m": 5,
  "15m": 15,
  "1h": 60,
  "4h": 240,
};

function lastCandleOpen(date: string, timeframe: string) {
  const nextMidnight = new Date(`${date}T00:00:00.000Z`);
  nextMidnight.setUTCDate(nextMidnight.getUTCDate() + 1);
  return new Date(
    nextMidnight.getTime() - CANDLE_MINUTES[timeframe] * 60_000,
  ).toISOString();
}

function formatPercent(value: number | null) {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function formatNumber(value: number | null, digits = 2) {
  return value === null ? "—" : value.toFixed(digits);
}

function formatMoney(value: number | null) {
  return value === null
    ? "—"
    : new Intl.NumberFormat("en-US", {
        style: "currency",
        currency: "USD",
      }).format(value);
}

function displayDate(value: string) {
  return new Date(value).toLocaleDateString("en-US", { timeZone: "UTC" });
}

function parametersText(parameters: Record<string, unknown>) {
  return Object.entries(parameters)
    .map(([key, value]) => `${key}: ${JSON.stringify(value)}`)
    .join(", ");
}

interface DiscoveryProps {
  onViewTrade?: (trade: SelectedTrade) => void;
  onClearTrade?: () => void;
  onClearTrace?: (nextExperimentId?: string | null) => void;
  onViewTrace?: (
    identity: TraceIdentity,
    trades: readonly StoredTrade[],
  ) => void;
  onLoadInBacktest?: (preset: BacktestPreset) => void;
}

type DiscoveryView = "leaderboard" | "runs";
const PAGE_SIZE = 20;

function signClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "";
  return value > 0 ? "pos-text" : "neg-text";
}

function parseDiscoveryHash(hash: string): {
  view: DiscoveryView;
  experimentId: string | null;
} {
  if (hash.startsWith("#discovery/runs")) {
    return { view: "runs", experimentId: null };
  }
  if (hash.startsWith("#discovery/experiments/")) {
    const id = decodeURIComponent(
      hash.slice("#discovery/experiments/".length),
    ).trim();
    return { view: "leaderboard", experimentId: id || null };
  }
  return { view: "leaderboard", experimentId: null };
}

function pushDiscoveryHash(hash: string) {
  const current = window.location.hash;
  if ((!current || current.startsWith("#discovery")) && current !== hash) {
    window.history.pushState(null, "", hash);
  }
}

export function Discovery({
  onViewTrade,
  onClearTrade,
  onClearTrace,
  onViewTrace,
  onLoadInBacktest,
}: DiscoveryProps) {
  const [discoveryView, setDiscoveryView] = useState<DiscoveryView>(
    () => parseDiscoveryHash(window.location.hash).view,
  );
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [start, setStart] = useState(DEFAULT_START);
  const [end, setEnd] = useState(DEFAULT_END);
  const [sortBy, setSortBy] = useState<SortMetric>("score");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fixture, setFixture] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(
    () => parseDiscoveryHash(window.location.hash).experimentId,
  );
  const selectedIdRef = useRef(selectedId);
  selectedIdRef.current = selectedId;
  const [details, setDetails] = useState<ExperimentDetails | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [tradeError, setTradeError] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailCandles, setDetailCandles] = useState<Candle[]>([]);
  const [storedTrades, setStoredTrades] = useState<{
    id: string;
    rows: StoredTrade[];
  } | null>(null);
  const [selectedTradeIndex, setSelectedTradeIndex] = useState<number | null>(
    null,
  );
  const [rangeExperiments, setRangeExperiments] = useState<
    RangeExperimentEntry[] | null
  >(null);
  const [rangeLoading, setRangeLoading] = useState(false);
  const [rangeError, setRangeError] = useState<string | null>(null);
  const [runsPage, setRunsPage] = useState(1);
  const [tradesPage, setTradesPage] = useState(1);
  const subTabsRef = useRef<HTMLDivElement>(null);
  const [subTabIndicator, setSubTabIndicator] = useState({
    left: 0,
    width: 0,
    visible: false,
  });

  useLayoutEffect(() => {
    if (selectedId !== null) return;
    const update = () => {
      const active = subTabsRef.current?.querySelector<HTMLElement>(
        ".discovery-view-tab.active",
      );
      if (!active) return;
      setSubTabIndicator({
        left: active.offsetLeft,
        width: active.offsetWidth,
        visible: true,
      });
    };
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [discoveryView, selectedId]);

  useEffect(() => {
    setRunsPage(1);
  }, [symbol, timeframe, start, end]);

  useEffect(() => {
    setTradesPage(1);
  }, [selectedId]);

  const loadRangeExperiments = useCallback(async () => {
    if (!start || !end || start > end) return;
    setRangeLoading(true);
    setRangeError(null);
    try {
      const params = new URLSearchParams({
        symbol,
        timeframe,
        start: new Date(`${start}T00:00:00.000Z`).toISOString(),
        end: lastCandleOpen(end, timeframe),
      });
      const response = await fetch(`/api/experiments?${params}`, {
        cache: "no-store",
      });
      const rows = await readJson<RangeExperimentEntry[]>(response);
      setRangeExperiments(rows);
    } catch (cause) {
      setRangeError(
        cause instanceof Error
          ? cause.message
          : "Unable to load experiments in range",
      );
    } finally {
      setRangeLoading(false);
    }
  }, [end, start, symbol, timeframe]);

  useEffect(() => {
    if (discoveryView === "runs" && selectedId === null) {
      void loadRangeExperiments();
    }
  }, [discoveryView, loadRangeExperiments, selectedId]);

  const refreshLeaderboard = useRef<(() => void) | undefined>(undefined);
  const loadLeaderboard = useCallback(
    async (
      params: URLSearchParams,
      signal: AbortSignal,
      background: boolean,
    ) => {
      if (!background) {
        setLoading(true);
        setError(null);
      }
      try {
        const response = await fetch(`/api/leaderboard?${params}`, {
          signal,
          cache: "no-store",
        });
        const rows = await readJson<LeaderboardEntry[]>(response);
        if (signal?.aborted) return;
        setEntries(rows);
        setFixture(
          response.headers.get("X-Fixture-Source") === "deterministic",
        );
        setSelectedId((current) =>
          current && rows.some((entry) => entry.experiment_id === current)
            ? current
            : null,
        );
        setDetails((current) =>
          current && rows.some((entry) => entry.experiment_id === current.id)
            ? current
            : null,
        );
        if (
          selectedIdRef.current &&
          !rows.some((entry) => entry.experiment_id === selectedIdRef.current)
        ) {
          setStoredTrades(null);
          setSelectedTradeIndex(null);
          onClearTrade?.();
          onClearTrace?.();
        }
        setError(null);
      } catch (cause) {
        if (signal?.aborted) return;
        setStoredTrades(null);
        setSelectedTradeIndex(null);
        onClearTrade?.();
        onClearTrace?.();
        setError(
          cause instanceof Error ? cause.message : "Unable to load leaderboard",
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [onClearTrade, onClearTrace],
  );

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let socket: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let loadingRanking = false;
    let pending = false;

    if (!start || !end || start > end) {
      setLoading(false);
      setError("Choose a valid start and end date.");
      return;
    }
    const context = {
      symbol,
      timeframe,
      start: new Date(`${start}T00:00:00.000Z`).toISOString(),
      end: lastCandleOpen(end, timeframe),
    };
    const params = new URLSearchParams(context);

    async function refresh(background: boolean) {
      if (signal.aborted) return;
      if (loadingRanking) {
        pending = true;
        return;
      }
      loadingRanking = true;
      try {
        await loadLeaderboard(params, signal, background);
      } finally {
        loadingRanking = false;
        if (pending) {
          pending = false;
          void refresh(true);
        }
      }
    }

    function connect() {
      if (signal.aborted) return;
      const address = new URL("/ws", window.location.href);
      address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
      const connection = new WebSocket(address);
      socket = connection;
      connection.addEventListener("open", () => {
        if (signal.aborted) return;
        connection.send(
          JSON.stringify({
            action: "subscribe",
            topic: "leaderboard",
            ...context,
          }),
        );
      });
      connection.addEventListener("message", (event) => {
        if (
          signal.aborted ||
          socket !== connection ||
          typeof event.data !== "string"
        )
          return;
        try {
          const update = JSON.parse(event.data);
          if (
            update?.type === "leaderboard_updated" ||
            (update?.type === "subscribed" && update.topic === "leaderboard")
          ) {
            void refresh(true);
          }
        } catch {
          // Ignore malformed messages. The HTTP leaderboard remains authoritative.
        }
      });
      connection.addEventListener("close", () => {
        if (!signal.aborted && socket === connection)
          retry = setTimeout(connect, 1_000);
      });
    }

    refreshLeaderboard.current = () => void refresh(false);
    void refresh(false);
    connect();
    return () => {
      controller.abort();
      clearTimeout(retry);
      socket?.close();
      refreshLeaderboard.current = undefined;
    };
  }, [end, loadLeaderboard, start, symbol, timeframe]);

  useEffect(() => {
    if (selectedId === null) return;
    const controller = new AbortController();
    setDetails(null);
    setStoredTrades(null);
    setSelectedTradeIndex(null);
    setDetailError(null);
    setTradeError(null);
    setDetailLoading(true);
    const id = selectedId;
    void Promise.allSettled([
      fetch(`/api/experiments/${encodeURIComponent(id)}`, {
        signal: controller.signal,
      }).then(readJson<ExperimentDetails>),
      fetch(`/api/experiments/${encodeURIComponent(id)}/trades`, {
        signal: controller.signal,
      }).then(readJson<StoredTrade[]>),
    ])
      .then(([detailResult, tradeResult]) => {
        if (controller.signal.aborted) return;
        if (detailResult.status === "rejected") throw detailResult.reason;
        const result = detailResult.value;
        if (result.id !== id) {
          throw new Error("Experiment details did not match the selection.");
        }
        setDetails(result);
        if (tradeResult.status === "rejected") {
          setTradeError(
            tradeResult.reason instanceof Error
              ? tradeResult.reason.message
              : "Unable to load stored trades",
          );
          onClearTrade?.();
          return;
        }
        const rows = tradeResult.value;
        if (!Array.isArray(rows)) {
          setTradeError("Experiment trades did not match the selection.");
          onClearTrade?.();
          return;
        }
        setStoredTrades({ id, rows });
        setSelectedTradeIndex(rows.length ? 0 : null);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setDetails(null);
          setStoredTrades(null);
          onClearTrade?.();
          setDetailError(
            cause instanceof Error
              ? cause.message
              : "Unable to load experiment",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setDetailLoading(false);
      });
    return () => controller.abort();
  }, [onClearTrade, selectedId]);

  useEffect(() => {
    if (!details || details.id !== selectedId) {
      setDetailCandles([]);
      return;
    }
    const controller = new AbortController();
    const params = new URLSearchParams({
      symbol: details.inputs.symbol,
      timeframe: details.inputs.timeframe,
      start: details.inputs.dataset_start,
      end: details.inputs.dataset_end,
    });
    void fetch(`/api/candles?${params}`, { signal: controller.signal })
      .then(readJson<unknown[]>)
      .then((rows) => {
        if (controller.signal.aborted) return;
        const normalized = Array.isArray(rows)
          ? rows
              .map((row) => normalizeCandle(row))
              .filter(
                (row): row is Candle =>
                  row !== null &&
                  row.symbol === details.inputs.symbol &&
                  row.timeframe === details.inputs.timeframe,
              )
          : [];
        setDetailCandles(normalized);
      })
      .catch(() => {
        if (!controller.signal.aborted) setDetailCandles([]);
      });
    return () => controller.abort();
  }, [details, selectedId]);

  useEffect(() => {
    const syncDiscovery = () => {
      const next = parseDiscoveryHash(window.location.hash);
      setDiscoveryView(next.view);
      setSelectedId(next.experimentId);
    };
    window.addEventListener("hashchange", syncDiscovery);
    window.addEventListener("popstate", syncDiscovery);
    return () => {
      window.removeEventListener("hashchange", syncDiscovery);
      window.removeEventListener("popstate", syncDiscovery);
    };
  }, []);

  function switchDiscoveryView(nextView: DiscoveryView) {
    setDiscoveryView(nextView);
    pushDiscoveryHash(`#discovery/${nextView}`);
  }

  function selectExperiment(id: string | null) {
    if (id !== selectedId || id === null) {
      onClearTrade?.();
      onClearTrace?.(id);
      setStoredTrades(null);
      setSelectedTradeIndex(null);
      setDetails(null);
    }
    setSelectedId(id);
    pushDiscoveryHash(
      id
        ? `#discovery/experiments/${encodeURIComponent(id)}`
        : `#discovery/${discoveryView}`,
    );
  }

  function viewTrade() {
    const row =
      selectedTradeIndex === null
        ? null
        : storedTrades?.rows[selectedTradeIndex];
    if (
      !row ||
      !details ||
      details.id !== selectedId ||
      storedTrades?.id !== selectedId ||
      !isSupportedSymbol(details.inputs.symbol) ||
      !isSupportedTimeframe(details.inputs.timeframe)
    )
      return;
    onViewTrade?.({
      experimentId: details.id,
      symbol: details.inputs.symbol,
      timeframe: details.inputs.timeframe,
      trade: row,
    });
  }

  const orderedEntries = [...entries].sort((left, right) => {
    if (sortBy === "score") return left.rank - right.rank;
    const leftValue = left.metrics[sortBy];
    const rightValue = right.metrics[sortBy];
    if (leftValue === null) return 1;
    if (rightValue === null) return -1;
    return (sortBy === "max_drawdown" ? 1 : -1) * (leftValue - rightValue);
  });
  const traceIdentity: TraceIdentity | null =
    details &&
    details.id === selectedId &&
    isSupportedSymbol(details.inputs.symbol) &&
    isSupportedTimeframe(details.inputs.timeframe)
      ? {
          ...details.inputs,
          id: details.id,
          symbol: details.inputs.symbol,
          timeframe: details.inputs.timeframe,
        }
      : null;

  const selectedDetailTrade =
    selectedTradeIndex !== null && storedTrades?.id === selectedId
      ? (storedTrades.rows[selectedTradeIndex] ?? null)
      : null;

  return (
    <main className="content discovery-content">
      <div className="discovery-heading">
        <div className="discovery-title-row">
          <div>
            <h1>Discovery</h1>
            <p className="discovery-description">
              Compare completed experiments in one market context.
            </p>
          </div>
          {selectedId === null && (
            <div
              ref={subTabsRef}
              className="discovery-view-tabs"
              role="tablist"
              aria-label="Discovery views"
            >
              <button
                type="button"
                role="tab"
                aria-selected={discoveryView === "leaderboard"}
                className={`discovery-view-tab ${discoveryView === "leaderboard" ? "active" : ""}`}
                onClick={() => switchDiscoveryView("leaderboard")}
              >
                Leaderboard
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={discoveryView === "runs"}
                className={`discovery-view-tab ${discoveryView === "runs" ? "active" : ""}`}
                onClick={() => switchDiscoveryView("runs")}
              >
                Runs in range
              </button>
              <span
                className="tab-indicator"
                aria-hidden="true"
                style={{
                  width: `${subTabIndicator.width}px`,
                  transform: `translateX(${subTabIndicator.left}px)`,
                  opacity: subTabIndicator.visible ? 1 : 0,
                }}
              />
            </div>
          )}
        </div>
        <div className="discovery-actions">
          <span className="muted-meta mono">
            {symbol} {timeframe}, {start} to {end}
          </span>
          <Badge>Top 10</Badge>
          <Button
            type="button"
            onClick={() => refreshLeaderboard.current?.()}
            disabled={loading}
            aria-label={error ? "Retry leaderboard" : "Refresh leaderboard"}
          >
            {loading ? "Loading…" : error ? "Retry" : "Refresh"}
          </Button>
        </div>
      </div>

      {selectedId === null && (
        <>
          <section
            className="discovery-context"
            aria-label="Leaderboard context"
          >
            <label>
              Symbol
              <Select
                value={symbol}
                onChange={(event) => {
                  selectExperiment(null);
                  setSymbol(event.target.value);
                }}
              >
                <option>BTCUSDT</option>
                <option>ETHUSDT</option>
              </Select>
            </label>
            <label>
              Timeframe
              <Select
                value={timeframe}
                onChange={(event) => {
                  selectExperiment(null);
                  setTimeframe(event.target.value);
                }}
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
                onChange={(event) => {
                  selectExperiment(null);
                  setStart(event.target.value);
                }}
              />
            </label>
            <label>
              To
              <Input
                type="date"
                value={end}
                min={start}
                onChange={(event) => {
                  selectExperiment(null);
                  setEnd(event.target.value);
                }}
              />
            </label>
            <label className="sort-control">
              Sort leaderboard
              <Select
                value={sortBy}
                onChange={(event) =>
                  setSortBy(event.target.value as SortMetric)
                }
              >
                <option value="score">Score</option>
                <option value="total_return">Total return</option>
                <option value="win_rate">Win rate</option>
                <option value="max_drawdown">Max drawdown</option>
                <option value="sharpe_ratio">Sharpe ratio</option>
              </Select>
            </label>
          </section>

          {fixture && (
            <p className="fixture-note">Deterministic fixture data</p>
          )}
          {error && (
            <p className="discovery-error" role="alert">
              {error}
            </p>
          )}

          {discoveryView === "leaderboard" ? (
            <>
              <section className="leaderboard-panel" aria-label="Leaderboard">
                <div
                  className="leaderboard-scroll"
                  role="region"
                  aria-label="Leaderboard results"
                  tabIndex={0}
                >
                  <Table className="leaderboard-table">
                    <TableHeader>
                      <TableRow>
                        <TableHead scope="col">Rank</TableHead>
                        <TableHead scope="col">Strategy</TableHead>
                        <TableHead scope="col">Score</TableHead>
                        <TableHead scope="col">Total return</TableHead>
                        <TableHead scope="col">Net P/L</TableHead>
                        <TableHead scope="col">Win rate</TableHead>
                        <TableHead scope="col">Max DD</TableHead>
                        <TableHead scope="col">Trades</TableHead>
                        <TableHead scope="col">PF</TableHead>
                        <TableHead scope="col">Sharpe</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {loading ? (
                        <TableRow>
                          <TableCell colSpan={10} role="status">
                            Loading leaderboard…
                          </TableCell>
                        </TableRow>
                      ) : error ? (
                        <TableRow>
                          <TableCell colSpan={10}>
                            Leaderboard could not be loaded.
                          </TableCell>
                        </TableRow>
                      ) : entries.length === 0 ? (
                        <TableRow>
                          <TableCell colSpan={10}>
                            <div className="leaderboard-empty">
                              <strong>
                                No eligible experiments in this context.
                              </strong>
                              <span>
                                Try another symbol, timeframe, or date range.
                              </span>
                            </div>
                          </TableCell>
                        </TableRow>
                      ) : (
                        orderedEntries.map((entry) => (
                          <TableRow
                            key={entry.experiment_id}
                            className={
                              entry.experiment_id === selectedId
                                ? "selected-row"
                                : undefined
                            }
                          >
                            <TableCell
                              className={
                                entry.rank === 1 ? "accent-text" : undefined
                              }
                            >
                              {entry.rank}
                            </TableCell>
                            <TableCell>
                              <button
                                className="experiment-select"
                                type="button"
                                aria-pressed={
                                  entry.experiment_id === selectedId
                                }
                                aria-label={`Select experiment ${entry.experiment_id}`}
                                onClick={() =>
                                  selectExperiment(entry.experiment_id)
                                }
                              >
                                {entry.strategy_definition_id.replaceAll(
                                  "-",
                                  " ",
                                )}
                              </button>
                            </TableCell>
                            <TableCell className="font-semibold">
                              {formatNumber(entry.score, 1)}
                            </TableCell>
                            <TableCell
                              className={signClass(entry.metrics.total_return)}
                            >
                              {formatPercent(entry.metrics.total_return)}
                            </TableCell>
                            <TableCell
                              className={signClass(entry.metrics.net_pnl)}
                            >
                              {formatMoney(entry.metrics.net_pnl)}
                            </TableCell>
                            <TableCell>
                              {formatPercent(entry.metrics.win_rate)}
                            </TableCell>
                            <TableCell
                              className={
                                entry.metrics.max_drawdown
                                  ? "neg-text"
                                  : undefined
                              }
                            >
                              {formatPercent(entry.metrics.max_drawdown)}
                            </TableCell>
                            <TableCell>
                              {entry.metrics.trade_count ?? "—"}
                            </TableCell>
                            <TableCell>
                              {formatNumber(entry.metrics.profit_factor)}
                            </TableCell>
                            <TableCell>
                              {formatNumber(entry.metrics.sharpe_ratio)}
                            </TableCell>
                          </TableRow>
                        ))
                      )}
                    </TableBody>
                  </Table>
                </div>
              </section>

              <details className="ranking-note">
                <summary>How ranking works</summary>
                <p>
                  Score ranks eligible experiments in this context. Ties break
                  by higher total return, then lower maximum drawdown, then
                  earlier completion.
                </p>
              </details>
              <p className="null-metric-note">
                Experiments without profit factor or Sharpe ratio are not
                eligible for ranking.
              </p>
            </>
          ) : (
            <section className="leaderboard-panel" aria-label="Runs in range">
              {rangeError && (
                <p className="discovery-error" role="alert">
                  {rangeError}
                </p>
              )}
              <div className="leaderboard-scroll">
                <Table className="leaderboard-table">
                  <TableHeader>
                    <TableRow>
                      <TableHead scope="col">Strategy</TableHead>
                      <TableHead scope="col">Date range (UTC)</TableHead>
                      <TableHead scope="col">Total return</TableHead>
                      <TableHead scope="col">Trades</TableHead>
                      <TableHead scope="col">Action</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rangeLoading ? (
                      <TableRow>
                        <TableCell colSpan={5} className="empty-cell">
                          Loading runs…
                        </TableCell>
                      </TableRow>
                    ) : !rangeExperiments || rangeExperiments.length === 0 ? (
                      <TableRow>
                        <TableCell colSpan={5} className="empty-cell">
                          No completed experiments found inside {start} – {end}.
                        </TableCell>
                      </TableRow>
                    ) : (
                      (() => {
                        const runsStart = (runsPage - 1) * PAGE_SIZE;
                        return rangeExperiments
                          .slice(runsStart, runsStart + PAGE_SIZE)
                          .map((item) => {
                            const itemStart = item.dataset_start.slice(0, 10);
                            const itemEnd = item.dataset_end.slice(0, 10);
                            return (
                              <TableRow key={item.experiment_id}>
                                <TableCell>
                                  {item.strategy_definition_id} · v
                                  {item.strategy_version}
                                </TableCell>
                                <TableCell className="mono">
                                  {itemStart} – {itemEnd}
                                </TableCell>
                                <TableCell
                                  className={signClass(
                                    item.metrics.total_return,
                                  )}
                                >
                                  {formatPercent(
                                    item.metrics.total_return ?? null,
                                  )}
                                </TableCell>
                                <TableCell>
                                  {item.metrics.trade_count ?? "—"}
                                </TableCell>
                                <TableCell>
                                  <Button
                                    type="button"
                                    size="sm"
                                    onClick={() => {
                                      selectExperiment(null);
                                      setStart(itemStart);
                                      setEnd(itemEnd);
                                      setDiscoveryView("leaderboard");
                                    }}
                                  >
                                    Use this range
                                  </Button>
                                </TableCell>
                              </TableRow>
                            );
                          });
                      })()
                    )}
                  </TableBody>
                </Table>
              </div>
              {!rangeLoading &&
                rangeExperiments &&
                rangeExperiments.length > PAGE_SIZE && (
                  <div
                    className="pagination-bar"
                    role="navigation"
                    aria-label="Runs pagination"
                  >
                    <span className="mono">
                      Showing {(runsPage - 1) * PAGE_SIZE + 1}–
                      {Math.min(runsPage * PAGE_SIZE, rangeExperiments.length)}{" "}
                      of {rangeExperiments.length} runs
                    </span>
                    <div className="pagination-actions">
                      <Button
                        type="button"
                        size="sm"
                        disabled={runsPage <= 1}
                        onClick={() =>
                          setRunsPage((page) => Math.max(1, page - 1))
                        }
                      >
                        Previous
                      </Button>
                      <span className="mono">
                        Page {runsPage} of{" "}
                        {Math.ceil(rangeExperiments.length / PAGE_SIZE)}
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        disabled={
                          runsPage >=
                          Math.ceil(rangeExperiments.length / PAGE_SIZE)
                        }
                        onClick={() =>
                          setRunsPage((page) =>
                            Math.min(
                              Math.ceil(rangeExperiments.length / PAGE_SIZE),
                              page + 1,
                            ),
                          )
                        }
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                )}
            </section>
          )}
        </>
      )}

      {selectedId && (
        <section
          className="experiment-details"
          aria-label="Selected experiment details"
          aria-live="polite"
        >
          <div className="details-heading">
            <div className="discovery-actions">
              <Button type="button" onClick={() => selectExperiment(null)}>
                ← Back to Leaderboard
              </Button>
              <h2>Experiment details</h2>
            </div>
            <div className="discovery-actions">
              {details && onLoadInBacktest && (
                <Button
                  type="button"
                  variant="ink"
                  onClick={() =>
                    onLoadInBacktest({
                      symbol: details.inputs.symbol,
                      timeframe: details.inputs.timeframe,
                      start: details.inputs.dataset_start,
                      end: details.inputs.dataset_end,
                      strategyDefinitionId:
                        details.inputs.strategy_definition_id,
                      strategyVersion: details.inputs.strategy_version,
                      initialEquity: details.inputs.initial_equity,
                      feesBps: details.inputs.fees_bps,
                      slippageBps: details.inputs.slippage_bps,
                      seed: details.inputs.seed,
                    })
                  }
                >
                  Load in Backtest
                </Button>
              )}
              <span>{selectedId}</span>
            </div>
          </div>
          {detailLoading && <p role="status">Loading experiment details…</p>}
          {detailError && (
            <p role="alert">
              {detailError}{" "}
              <button
                className="text-button"
                type="button"
                onClick={() => selectExperiment(null)}
              >
                Close details
              </button>
            </p>
          )}
          {details && (
            <>
              <dl className="details-grid">
                <div>
                  <dt>Strategy version</dt>
                  <dd>
                    {details.inputs.strategy_definition_id} · Version{" "}
                    {details.inputs.strategy_version}
                  </dd>
                </div>
                <div>
                  <dt>Parameters</dt>
                  <dd>{parametersText(details.inputs.parameters)}</dd>
                </div>
                <div>
                  <dt>Dataset</dt>
                  <dd>
                    {details.inputs.symbol} {details.inputs.timeframe},{" "}
                    {displayDate(details.inputs.dataset_start)} to{" "}
                    {displayDate(details.inputs.dataset_end)}
                  </dd>
                </div>
                <div>
                  <dt>Dataset hash</dt>
                  <dd>{details.inputs.dataset_hash}</dd>
                </div>
                <div>
                  <dt>Seed</dt>
                  <dd>{details.inputs.seed ?? "—"}</dd>
                </div>
                <div>
                  <dt>Engine version</dt>
                  <dd>{details.inputs.engine_version}</dd>
                </div>
                <div>
                  <dt>Code revision</dt>
                  <dd>{details.inputs.code_revision}</dd>
                </div>
              </dl>
              <div className="discovery-inline-chart">
                <ExperimentChart
                  candles={detailCandles}
                  selectedTrade={selectedDetailTrade}
                  ariaLabel="Experiment price chart"
                  height={280}
                />
              </div>
            </>
          )}
          {traceIdentity && (
            <div className="trace-action">
              <Button
                type="button"
                onClick={() =>
                  onViewTrace?.(
                    traceIdentity,
                    storedTrades?.id === traceIdentity.id
                      ? storedTrades.rows
                      : [],
                  )
                }
              >
                Build and view historical trace
              </Button>
              <span>
                Requests this experiment only; its stored dataset and strategy
                inputs are unchanged.
              </span>
            </div>
          )}
          {details && tradeError && <p role="alert">{tradeError}</p>}
          {detailLoading && <p role="status">Loading stored trades…</p>}
          {details && storedTrades?.id === selectedId && (
            <section className="trade-selection" aria-label="Stored trades">
              <div className="trade-heading">
                <h3>Trades</h3>
                <span>
                  {details.inputs.symbol} · {details.inputs.timeframe}
                </span>
              </div>
              {storedTrades.rows.length === 0 ? (
                <p>No trades in this experiment.</p>
              ) : (
                <div
                  className="leaderboard-scroll"
                  role="region"
                  aria-label="Stored trade results"
                  tabIndex={0}
                >
                  <table className="leaderboard-table trade-table">
                    <thead>
                      <tr>
                        <th scope="col">Trade</th>
                        <th scope="col">Side</th>
                        <th scope="col">Entry</th>
                        <th scope="col">Exit</th>
                        <th scope="col">Net P/L</th>
                        <th scope="col">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(() => {
                        const pageStart = (tradesPage - 1) * PAGE_SIZE;
                        return storedTrades.rows
                          .slice(pageStart, pageStart + PAGE_SIZE)
                          .map((trade, offset) => {
                            const index = pageStart + offset;
                            return (
                              <tr
                                key={index}
                                className={
                                  index === selectedTradeIndex
                                    ? "selected-row"
                                    : undefined
                                }
                              >
                                <td>
                                  <button
                                    type="button"
                                    className="experiment-select"
                                    aria-label={`Select trade ${index + 1}`}
                                    aria-pressed={index === selectedTradeIndex}
                                    onClick={() => setSelectedTradeIndex(index)}
                                  >
                                    {String(index + 1).padStart(2, "0")}
                                    {index === selectedTradeIndex
                                      ? " · Selected"
                                      : ""}
                                  </button>
                                </td>
                                <td
                                  className={
                                    trade.side === "long"
                                      ? "pos-text"
                                      : "neg-text"
                                  }
                                >
                                  {trade.side}
                                </td>
                                <td>
                                  {new Date(trade.entry_time).toLocaleString(
                                    "en-US",
                                    { timeZone: "UTC" },
                                  )}{" "}
                                  UTC · {formatNumber(trade.entry_price)}
                                </td>
                                <td>
                                  {new Date(trade.exit_time).toLocaleString(
                                    "en-US",
                                    { timeZone: "UTC" },
                                  )}{" "}
                                  UTC · {formatNumber(trade.exit_price)}
                                </td>
                                <td className={signClass(trade.pnl)}>
                                  {formatMoney(trade.pnl)}
                                </td>
                                <td>
                                  {index === selectedTradeIndex && (
                                    <Button
                                      type="button"
                                      size="sm"
                                      onClick={viewTrade}
                                    >
                                      View on Realtime
                                    </Button>
                                  )}
                                </td>
                              </tr>
                            );
                          });
                      })()}
                    </tbody>
                  </table>
                </div>
              )}
              {storedTrades.rows.length > PAGE_SIZE && (
                <div
                  className="pagination-bar"
                  role="navigation"
                  aria-label="Trades pagination"
                >
                  <span className="mono">
                    Showing {(tradesPage - 1) * PAGE_SIZE + 1}–
                    {Math.min(tradesPage * PAGE_SIZE, storedTrades.rows.length)}{" "}
                    of {storedTrades.rows.length} trades
                  </span>
                  <div className="pagination-actions">
                    <Button
                      type="button"
                      size="sm"
                      disabled={tradesPage <= 1}
                      onClick={() =>
                        setTradesPage((page) => Math.max(1, page - 1))
                      }
                    >
                      Previous
                    </Button>
                    <span className="mono">
                      Page {tradesPage} of{" "}
                      {Math.ceil(storedTrades.rows.length / PAGE_SIZE)}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      disabled={
                        tradesPage >=
                        Math.ceil(storedTrades.rows.length / PAGE_SIZE)
                      }
                      onClick={() =>
                        setTradesPage((page) =>
                          Math.min(
                            Math.ceil(storedTrades.rows.length / PAGE_SIZE),
                            page + 1,
                          ),
                        )
                      }
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </section>
          )}
        </section>
      )}
    </main>
  );
}
