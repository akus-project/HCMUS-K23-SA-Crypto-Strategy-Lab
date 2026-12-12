import { useCallback, useEffect, useRef, useState } from "react";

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
    seed: number | null;
    engine_version: string;
    code_revision: string;
  };
};

const DEFAULT_START = "2026-01-01";
const DEFAULT_END = "2026-03-31";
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

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = response.statusText || `HTTP ${response.status}`;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body &&
        typeof body.detail === "string"
      ) {
        message = body.detail;
      }
    } catch {
      // Keep the HTTP status when the response has no JSON body.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export function Discovery() {
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [start, setStart] = useState(DEFAULT_START);
  const [end, setEnd] = useState(DEFAULT_END);
  const [sortBy, setSortBy] = useState<SortMetric>("score");
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fixture, setFixture] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [details, setDetails] = useState<ExperimentDetails | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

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
        setError(null);
      } catch (cause) {
        if (signal?.aborted) return;
        setError(
          cause instanceof Error ? cause.message : "Unable to load leaderboard",
        );
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    [],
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
    setDetailError(null);
    setDetailLoading(true);
    void fetch(`/api/experiments/${encodeURIComponent(selectedId)}`, {
      signal: controller.signal,
    })
      .then(readJson<ExperimentDetails>)
      .then((result) => {
        if (!controller.signal.aborted) setDetails(result);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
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
  }, [selectedId]);

  const orderedEntries = [...entries].sort((left, right) => {
    if (sortBy === "score") return left.rank - right.rank;
    const leftValue = left.metrics[sortBy];
    const rightValue = right.metrics[sortBy];
    if (leftValue === null) return 1;
    if (rightValue === null) return -1;
    return (sortBy === "max_drawdown" ? 1 : -1) * (leftValue - rightValue);
  });

  return (
    <main className="content discovery-content">
      <div className="discovery-heading">
        <div>
          <h1>Discovery</h1>
          <p className="discovery-description">
            Compare completed experiments in one market context.
          </p>
        </div>
        <div className="discovery-actions">
          <span className="badge">Top 10</span>
          <button
            className="button"
            type="button"
            onClick={() => refreshLeaderboard.current?.()}
            disabled={loading}
            aria-label={error ? "Retry leaderboard" : "Refresh leaderboard"}
          >
            {loading ? "Loading…" : error ? "Retry" : "Refresh"}
          </button>
        </div>
      </div>

      <section className="discovery-context" aria-label="Leaderboard context">
        <label>
          Symbol
          <select
            value={symbol}
            onChange={(event) => setSymbol(event.target.value)}
          >
            <option>BTCUSDT</option>
            <option>ETHUSDT</option>
          </select>
        </label>
        <label>
          Timeframe
          <select
            value={timeframe}
            onChange={(event) => setTimeframe(event.target.value)}
          >
            <option>5m</option>
            <option>15m</option>
            <option>1h</option>
            <option>4h</option>
          </select>
        </label>
        <label>
          From
          <input
            type="date"
            value={start}
            max={end}
            onChange={(event) => setStart(event.target.value)}
          />
        </label>
        <label>
          To
          <input
            type="date"
            value={end}
            min={start}
            onChange={(event) => setEnd(event.target.value)}
          />
        </label>
        <label className="sort-control">
          Sort leaderboard
          <select
            value={sortBy}
            onChange={(event) => setSortBy(event.target.value as SortMetric)}
          >
            <option value="score">Score</option>
            <option value="total_return">Total return</option>
            <option value="win_rate">Win rate</option>
            <option value="max_drawdown">Max drawdown</option>
            <option value="sharpe_ratio">Sharpe ratio</option>
          </select>
        </label>
      </section>

      {fixture && <p className="fixture-note">Deterministic fixture data</p>}
      {error && (
        <p className="discovery-error" role="alert">
          {error}
        </p>
      )}

      <section className="leaderboard-panel" aria-label="Leaderboard">
        <div
          className="leaderboard-scroll"
          role="region"
          aria-label="Leaderboard results"
          tabIndex={0}
        >
          <table className="leaderboard-table">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Strategy</th>
                <th scope="col">Score</th>
                <th scope="col">Total return</th>
                <th scope="col">Net P/L</th>
                <th scope="col">Win rate</th>
                <th scope="col">Max DD</th>
                <th scope="col">Trades</th>
                <th scope="col">PF</th>
                <th scope="col">Sharpe</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={10} role="status">
                    Loading leaderboard…
                  </td>
                </tr>
              ) : error ? (
                <tr>
                  <td colSpan={10}>Leaderboard could not be loaded.</td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={10}>
                    <div className="leaderboard-empty">
                      <strong>No eligible experiments in this context.</strong>
                      <span>Try another symbol, timeframe, or date range.</span>
                    </div>
                  </td>
                </tr>
              ) : (
                orderedEntries.map((entry) => (
                  <tr
                    key={entry.experiment_id}
                    className={
                      entry.experiment_id === selectedId
                        ? "selected-row"
                        : undefined
                    }
                  >
                    <td>{entry.rank}</td>
                    <td>
                      <button
                        className="experiment-select"
                        type="button"
                        aria-pressed={entry.experiment_id === selectedId}
                        aria-label={`Select experiment ${entry.experiment_id}`}
                        onClick={() => setSelectedId(entry.experiment_id)}
                      >
                        {entry.strategy_definition_id.replaceAll("-", " ")}
                      </button>
                    </td>
                    <td>{formatNumber(entry.score, 1)}</td>
                    <td>{formatPercent(entry.metrics.total_return)}</td>
                    <td>{formatMoney(entry.metrics.net_pnl)}</td>
                    <td>{formatPercent(entry.metrics.win_rate)}</td>
                    <td>{formatPercent(entry.metrics.max_drawdown)}</td>
                    <td>{entry.metrics.trade_count ?? "—"}</td>
                    <td>{formatNumber(entry.metrics.profit_factor)}</td>
                    <td>{formatNumber(entry.metrics.sharpe_ratio)}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <details className="ranking-note">
        <summary>How ranking works</summary>
        <p>
          Score ranks eligible experiments in this context. Ties break by higher
          total return, then lower maximum drawdown, then earlier completion.
        </p>
      </details>
      <p className="null-metric-note">
        Experiments without profit factor or Sharpe ratio are not eligible for
        ranking.
      </p>

      {selectedId && (
        <section
          className="experiment-details"
          aria-label="Selected experiment details"
          aria-live="polite"
        >
          <div className="details-heading">
            <h2>Experiment details</h2>
            <span>{selectedId}</span>
          </div>
          {detailLoading && <p role="status">Loading experiment details…</p>}
          {detailError && (
            <p role="alert">
              {detailError}{" "}
              <button
                className="text-button"
                type="button"
                onClick={() => setSelectedId(null)}
              >
                Close details
              </button>
            </p>
          )}
          {details && (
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
          )}
        </section>
      )}
    </main>
  );
}
