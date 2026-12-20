import { useCallback, useEffect, useRef, useState } from "react";
import { readJson } from "../api";

export type SchemaProperty = {
  type?: "integer" | "number" | "string" | "boolean";
  minimum?: number;
  maximum?: number;
  enum?: readonly (string | number)[];
};

export type ParameterSchema = {
  properties?: Record<string, SchemaProperty>;
  required?: readonly string[];
};

export type RegisteredStrategy = {
  id: string;
  parameter_schema: ParameterSchema;
};

export type StrategyDefinitionItem = {
  strategy_id: string;
  version: number;
  strategy_type: string;
  name: string;
  category: string;
  parameters: Record<string, unknown>;
  params_schema: ParameterSchema;
};

type SearchRunStatus = {
  run_id: string;
  status: string;
  stop_reason: string | null;
  error: string | null;
  completed_candidates?: number;
  failed_candidates?: number;
  total_candidates?: number;
};

type ExperimentResult = {
  id: string;
  status?: string;
  metrics?: Record<string, number | null>;
};

const CANDLE_MINUTES: Record<string, number> = {
  "1m": 1,
  "5m": 5,
  "15m": 15,
  "1h": 60,
  "4h": 240,
};

function lastCandleOpen(date: string, timeframe: string): string {
  const nextMidnight = new Date(`${date}T00:00:00.000Z`);
  nextMidnight.setUTCDate(nextMidnight.getUTCDate() + 1);
  return new Date(
    nextMidnight.getTime() - (CANDLE_MINUTES[timeframe] ?? 5) * 60_000,
  ).toISOString();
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

function yesterdayUtcDate(): string {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - 1);
  return date.toISOString().slice(0, 10);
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

function definitionKey(item: StrategyDefinitionItem): string {
  return `${item.strategy_id}:${item.version}`;
}

interface BuildRunWorkbenchProps {
  symbol: string;
  timeframe: string;
  start: string;
  end: string;
  onSymbolChange: (value: string) => void;
  onTimeframeChange: (value: string) => void;
  onStartChange: (value: string) => void;
  onEndChange: (value: string) => void;
  onRunCompleted?: () => void;
}

export function BuildRunWorkbench({
  symbol,
  timeframe,
  start,
  end,
  onSymbolChange,
  onTimeframeChange,
  onStartChange,
  onEndChange,
  onRunCompleted,
}: BuildRunWorkbenchProps) {
  const [mobilePane, setMobilePane] = useState<
    "library" | "composer" | "inspector"
  >("library");
  const [strategies, setStrategies] = useState<RegisteredStrategy[]>([]);
  const [definitions, setDefinitions] = useState<StrategyDefinitionItem[]>([]);
  const [catalogError, setCatalogError] = useState<string | null>(null);

  const [newType, setNewType] = useState("");
  const [newName, setNewName] = useState("");
  const [paramInputs, setParamInputs] = useState<Record<string, string>>({});
  const [savingDefinition, setSavingDefinition] = useState(false);
  const [definitionError, setDefinitionError] = useState<string | null>(null);

  const [selectedKeys, setSelectedKeys] = useState<string[]>([]);
  const [initialEquity, setInitialEquity] = useState("10000");
  const [feesBps, setFeesBps] = useState("10");
  const [slippageBps, setSlippageBps] = useState("5");
  const [seed, setSeed] = useState("42");
  const [maxCandidates, setMaxCandidates] = useState("20");
  const [maxDuration, setMaxDuration] = useState("");
  const [maxNoImprovement, setMaxNoImprovement] = useState("");

  const [submittingRun, setSubmittingRun] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [activeRun, setActiveRun] = useState<SearchRunStatus | null>(null);
  const [lastExperiment, setLastExperiment] = useState<ExperimentResult | null>(
    null,
  );
  const completedNotifiedRun = useRef<string | null>(null);

  const loadCatalog = useCallback(async (signal?: AbortSignal) => {
    try {
      const [strategiesResp, definitionsResp] = await Promise.all([
        fetch("/api/strategies", { signal }),
        fetch("/api/strategy-definitions", { signal }),
      ]);
      if (signal?.aborted) return;
      if (strategiesResp.ok) {
        const data = (await strategiesResp.json()) as {
          strategies?: RegisteredStrategy[];
        };
        const list = data.strategies ?? [];
        setStrategies(list);
        if (list.length > 0) {
          setNewType((current) => {
            const chosen =
              current && list.some((s) => s.id === current)
                ? current
                : list[0].id;
            const schema = list.find((s) => s.id === chosen)?.parameter_schema;
            setParamInputs((prev) =>
              Object.keys(prev).length > 0
                ? prev
                : defaultParamValues(chosen, schema),
            );
            return chosen;
          });
        }
      }
      if (definitionsResp.ok) {
        const data = (await definitionsResp.json()) as {
          definitions?: StrategyDefinitionItem[];
        };
        setDefinitions(data.definitions ?? []);
      } else if (definitionsResp.status >= 500) {
        const body = (await definitionsResp.json().catch(() => null)) as {
          detail?: string;
        } | null;
        setCatalogError(
          body?.detail ?? `Strategy service returned ${definitionsResp.status}`,
        );
      }
    } catch (cause) {
      if (!signal?.aborted) {
        setCatalogError(
          cause instanceof Error
            ? cause.message
            : "Unable to load strategy catalog",
        );
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadCatalog(controller.signal);
    return () => controller.abort();
  }, [loadCatalog]);

  const activeRunId = activeRun?.run_id ?? null;
  const activeRunStatus = activeRun?.status ?? null;
  useEffect(() => {
    if (
      !activeRunId ||
      (activeRunStatus !== "pending" &&
        activeRunStatus !== "running" &&
        activeRunStatus !== "pausing")
    ) {
      return;
    }
    const controller = new AbortController();
    const timer = setInterval(async () => {
      try {
        const response = await fetch(
          `/api/search-runs/${encodeURIComponent(activeRunId)}`,
          { signal: controller.signal },
        );
        if (!response.ok || controller.signal.aborted) return;
        const next = (await response.json()) as SearchRunStatus;
        setActiveRun(next);
        if (
          next.status !== "pending" &&
          next.status !== "running" &&
          next.status !== "pausing" &&
          completedNotifiedRun.current !== next.run_id
        ) {
          completedNotifiedRun.current = next.run_id;
          onRunCompleted?.();
        }
      } catch {
        // Keep polling on transient read errors.
      }
    }, 1500);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [activeRunId, activeRunStatus, onRunCompleted]);

  const selectedStrategy = strategies.find((s) => s.id === newType);
  const selectedDefinitions = definitions.filter((d) =>
    selectedKeys.includes(definitionKey(d)),
  );
  const distinctSelectedIds = new Set(
    selectedDefinitions.map((d) => d.strategy_id),
  );
  const hasStopCondition =
    Boolean(maxCandidates.trim()) ||
    Boolean(maxDuration.trim()) ||
    Boolean(maxNoImprovement.trim());

  function handleTypeChange(nextType: string) {
    setNewType(nextType);
    const schema = strategies.find((s) => s.id === nextType)?.parameter_schema;
    setParamInputs(defaultParamValues(nextType, schema));
    setDefinitionError(null);
  }

  function toggleSelection(item: StrategyDefinitionItem) {
    const key = definitionKey(item);
    setSelectedKeys((current) =>
      current.includes(key)
        ? current.filter((k) => k !== key)
        : [...current, key],
    );
  }

  async function handleSaveDefinition(event: React.FormEvent) {
    event.preventDefault();
    setDefinitionError(null);
    if (!newType) {
      setDefinitionError("Select a strategy type.");
      return;
    }
    if (!newName.trim()) {
      setDefinitionError("Enter a strategy definition name.");
      return;
    }
    let parameters: Record<string, unknown>;
    try {
      parameters = parseParamValues(
        paramInputs,
        selectedStrategy?.parameter_schema,
      );
    } catch (cause) {
      setDefinitionError(
        cause instanceof Error ? cause.message : "Invalid parameter value",
      );
      return;
    }

    setSavingDefinition(true);
    try {
      const response = await fetch("/api/strategy-definitions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_type: newType,
          name: newName.trim(),
          parameters,
        }),
      });
      const created = await readJson<StrategyDefinitionItem>(response);
      setDefinitions((current) => [created, ...current]);
      setSelectedKeys((current) => [...current, definitionKey(created)]);
      setNewName("");
    } catch (cause) {
      setDefinitionError(
        cause instanceof Error
          ? cause.message
          : "Unable to save strategy definition",
      );
    } finally {
      setSavingDefinition(false);
    }
  }

  async function handleRunBacktest() {
    if (selectedDefinitions.length === 0) return;
    setRunError(null);
    setSubmittingRun(true);
    try {
      const target = selectedDefinitions[0];
      const response = await fetch("/api/experiments", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol,
          timeframe,
          start: new Date(`${start}T00:00:00.000Z`).toISOString(),
          end: lastCandleOpen(end, timeframe),
          strategy_definition_id: target.strategy_id,
          strategy_version: target.version,
          initial_equity: Number(initialEquity),
          fees_bps: Number(feesBps),
          slippage_bps: Number(slippageBps),
          seed: seed.trim() ? Number(seed) : null,
        }),
      });
      const result = await readJson<ExperimentResult>(response);
      setLastExperiment(result);
      setActiveRun(null);
      onRunCompleted?.();
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : "Backtest request failed",
      );
    } finally {
      setSubmittingRun(false);
    }
  }

  async function handleRunSearch() {
    if (distinctSelectedIds.size < 2 || !hasStopCondition) return;
    setRunError(null);
    setSubmittingRun(true);
    try {
      const response = await fetch("/api/search-runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_versions: selectedDefinitions.map((d) => ({
            strategy_id: d.strategy_id,
            version: d.version,
          })),
          symbol,
          timeframe,
          start: new Date(`${start}T00:00:00.000Z`).toISOString(),
          end: lastCandleOpen(end, timeframe),
          seed: Number(seed || 42),
          initial_equity: Number(initialEquity),
          fees_bps: Number(feesBps),
          slippage_bps: Number(slippageBps),
          max_candidates: maxCandidates.trim() ? Number(maxCandidates) : null,
          max_duration_seconds: maxDuration.trim() ? Number(maxDuration) : null,
          max_no_improvement: maxNoImprovement.trim()
            ? Number(maxNoImprovement)
            : null,
        }),
      });
      const created = await readJson<SearchRunStatus>(response);
      completedNotifiedRun.current = null;
      setActiveRun(created);
      setLastExperiment(null);
      setMobilePane("inspector");
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : "Search run request failed",
      );
    } finally {
      setSubmittingRun(false);
    }
  }

  async function handlePauseResume(action: "pause" | "resume") {
    if (!activeRun) return;
    setRunError(null);
    try {
      const response = await fetch(
        `/api/search-runs/${encodeURIComponent(activeRun.run_id)}/${action}`,
        { method: "POST" },
      );
      const updated = await readJson<SearchRunStatus>(response);
      setActiveRun(updated);
    } catch (cause) {
      setRunError(
        cause instanceof Error ? cause.message : `Unable to ${action} run`,
      );
    }
  }

  function applyYesterdayRange() {
    const yesterday = yesterdayUtcDate();
    onStartChange(yesterday);
    onEndChange(yesterday);
  }

  function handleReset() {
    setSelectedKeys([]);
    applyYesterdayRange();
    setInitialEquity("10000");
    setFeesBps("10");
    setSlippageBps("5");
    setSeed("42");
    setMaxCandidates("20");
    setMaxDuration("");
    setMaxNoImprovement("");
    setRunError(null);
  }

  return (
    <section className="workbench-shell" aria-label="Build and run workbench">
      <div
        className="workbench-pane-tabs"
        role="tablist"
        aria-label="Workbench panes"
      >
        {(
          [
            ["library", "Library"],
            ["composer", "Composer"],
            ["inspector", "Run inspector"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={mobilePane === id}
            className={`workbench-pane-tab ${mobilePane === id ? "active" : ""}`}
            onClick={() => setMobilePane(id)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="workbench-grid">
        <section
          className={`workbench-pane ${mobilePane === "library" ? "pane-visible" : ""}`}
          aria-label="Strategy library"
        >
          <header className="pane-header">
            <h2>Strategy library</h2>
            <span className="muted-meta">{definitions.length} saved</span>
          </header>
          <div className="pane-body">
            {catalogError && (
              <p className="discovery-error" role="alert">
                {catalogError}
              </p>
            )}
            <form className="definition-form" onSubmit={handleSaveDefinition}>
              <h3>New definition</h3>
              <label>
                Strategy type
                <select
                  value={newType}
                  onChange={(e) => handleTypeChange(e.target.value)}
                >
                  {strategies.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.id}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Definition name
                <input
                  type="text"
                  value={newName}
                  placeholder="e.g. MA 9/21"
                  onChange={(e) => setNewName(e.target.value)}
                />
              </label>
              {Object.entries(
                selectedStrategy?.parameter_schema.properties ?? {},
              ).map(([paramName, rule]) => (
                <label key={paramName}>
                  {paramName}
                  {rule.enum ? (
                    <select
                      value={paramInputs[paramName] ?? ""}
                      onChange={(e) =>
                        setParamInputs((prev) => ({
                          ...prev,
                          [paramName]: e.target.value,
                        }))
                      }
                    >
                      {rule.enum.map((opt) => (
                        <option key={String(opt)} value={String(opt)}>
                          {String(opt)}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type={
                        rule.type === "integer" || rule.type === "number"
                          ? "number"
                          : "text"
                      }
                      step={rule.type === "integer" ? 1 : "any"}
                      min={rule.minimum}
                      max={rule.maximum}
                      value={paramInputs[paramName] ?? ""}
                      onChange={(e) =>
                        setParamInputs((prev) => ({
                          ...prev,
                          [paramName]: e.target.value,
                        }))
                      }
                    />
                  )}
                </label>
              ))}
              {definitionError && (
                <p className="discovery-error" role="alert">
                  {definitionError}
                </p>
              )}
              <button
                type="submit"
                className="button"
                disabled={savingDefinition || strategies.length === 0}
              >
                {savingDefinition ? "Saving…" : "Save definition"}
              </button>
            </form>

            <div className="saved-definitions">
              <h3>Saved definitions</h3>
              {definitions.length === 0 ? (
                <p className="muted-meta">
                  No saved definitions yet. Create one above to compose runs.
                </p>
              ) : (
                <ul className="definition-list">
                  {definitions.map((item) => {
                    const key = definitionKey(item);
                    const checked = selectedKeys.includes(key);
                    return (
                      <li key={key} className="definition-item">
                        <label className="definition-check">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleSelection(item)}
                          />
                          <span>
                            <strong>{item.name}</strong>{" "}
                            <span className="muted-meta">
                              {item.strategy_type} · v{item.version}
                            </span>
                          </span>
                        </label>
                        <code className="param-preview">
                          {JSON.stringify(item.parameters)}
                        </code>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </div>
        </section>

        <section
          className={`workbench-pane ${mobilePane === "composer" ? "pane-visible" : ""}`}
          aria-label="Run composer"
        >
          <header className="pane-header">
            <h2>Composite strategy</h2>
            <span className="muted-meta">
              {selectedDefinitions.length} selected · {symbol} {timeframe}
            </span>
          </header>
          <div className="pane-body">
            <div className="composer-selected">
              <div className="pane-header-inline">
                <h3>Selected definitions</h3>
                <button
                  type="button"
                  className="button"
                  onClick={applyYesterdayRange}
                >
                  Use yesterday (UTC)
                </button>
              </div>
              {selectedDefinitions.length === 0 ? (
                <p className="muted-meta">
                  Select 1 definition for a single backtest, or 2+ distinct
                  definitions for a bounded random search.
                </p>
              ) : (
                <ul className="selected-tags">
                  {selectedDefinitions.map((item) => (
                    <li key={definitionKey(item)} className="selected-tag">
                      <span>
                        {item.name} (v{item.version})
                      </span>
                      <button
                        type="button"
                        aria-label={`Remove ${item.name}`}
                        onClick={() => toggleSelection(item)}
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="composer-grid">
              <label>
                Symbol
                <select
                  value={symbol}
                  onChange={(e) => onSymbolChange(e.target.value)}
                >
                  <option>BTCUSDT</option>
                  <option>ETHUSDT</option>
                </select>
              </label>
              <label>
                Timeframe
                <select
                  value={timeframe}
                  onChange={(e) => onTimeframeChange(e.target.value)}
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
                  onChange={(e) => onStartChange(e.target.value)}
                />
              </label>
              <label>
                To
                <input
                  type="date"
                  value={end}
                  min={start}
                  onChange={(e) => onEndChange(e.target.value)}
                />
              </label>
              <label>
                Initial equity
                <input
                  type="number"
                  min={1}
                  value={initialEquity}
                  onChange={(e) => setInitialEquity(e.target.value)}
                />
              </label>
              <label>
                Fees (bps)
                <input
                  type="number"
                  min={0}
                  value={feesBps}
                  onChange={(e) => setFeesBps(e.target.value)}
                />
              </label>
              <label>
                Slippage (bps)
                <input
                  type="number"
                  min={0}
                  value={slippageBps}
                  onChange={(e) => setSlippageBps(e.target.value)}
                />
              </label>
              <label>
                Seed
                <input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(e.target.value)}
                />
              </label>
              <label>
                Max candidates
                <input
                  type="number"
                  min={1}
                  value={maxCandidates}
                  onChange={(e) => setMaxCandidates(e.target.value)}
                />
              </label>
              <label>
                Max duration (s)
                <input
                  type="number"
                  min={1}
                  placeholder="Optional"
                  value={maxDuration}
                  onChange={(e) => setMaxDuration(e.target.value)}
                />
              </label>
              <label>
                No-improvement limit
                <input
                  type="number"
                  min={1}
                  placeholder="Optional"
                  value={maxNoImprovement}
                  onChange={(e) => setMaxNoImprovement(e.target.value)}
                />
              </label>
            </div>
            {runError && (
              <p className="discovery-error" role="alert">
                {runError}
              </p>
            )}
          </div>
          <footer className="pane-footer">
            <button type="button" className="text-button" onClick={handleReset}>
              Reset
            </button>
            <div className="pane-footer-actions">
              <button
                type="button"
                className="button"
                disabled={submittingRun || selectedDefinitions.length === 0}
                onClick={handleRunBacktest}
              >
                Run backtest
              </button>
              <button
                type="button"
                className="button button-ink"
                disabled={
                  submittingRun ||
                  distinctSelectedIds.size < 2 ||
                  !hasStopCondition
                }
                onClick={handleRunSearch}
              >
                {submittingRun ? "Starting…" : "Run search"}
              </button>
            </div>
          </footer>
        </section>

        <section
          className={`workbench-pane ${mobilePane === "inspector" ? "pane-visible" : ""}`}
          aria-label="Run inspector"
        >
          <header className="pane-header">
            <h2>Run inspector</h2>
            {activeRun && <span className="badge">{activeRun.status}</span>}
          </header>
          <div className="pane-body">
            {activeRun ? (
              <div className="run-status-card">
                <dl className="evidence-list">
                  <div>
                    <dt>Run ID</dt>
                    <dd className="mono">{activeRun.run_id}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd>{activeRun.status}</dd>
                  </div>
                  {activeRun.completed_candidates !== undefined && (
                    <div>
                      <dt>Completed</dt>
                      <dd className="mono">{activeRun.completed_candidates}</dd>
                    </div>
                  )}
                  {activeRun.failed_candidates !== undefined && (
                    <div>
                      <dt>Failed</dt>
                      <dd className="mono">{activeRun.failed_candidates}</dd>
                    </div>
                  )}
                  {activeRun.stop_reason && (
                    <div>
                      <dt>Stop reason</dt>
                      <dd>{activeRun.stop_reason}</dd>
                    </div>
                  )}
                  {activeRun.error && (
                    <div>
                      <dt>Error</dt>
                      <dd className="neg-text">{activeRun.error}</dd>
                    </div>
                  )}
                </dl>
                <div className="run-controls">
                  {(activeRun.status === "pending" ||
                    activeRun.status === "running") && (
                    <button
                      type="button"
                      className="button"
                      onClick={() => handlePauseResume("pause")}
                    >
                      Pause
                    </button>
                  )}
                  {activeRun.status === "paused" && (
                    <button
                      type="button"
                      className="button"
                      onClick={() => handlePauseResume("resume")}
                    >
                      Resume
                    </button>
                  )}
                </div>
              </div>
            ) : lastExperiment ? (
              <div className="run-status-card">
                <dl className="evidence-list">
                  <div>
                    <dt>Experiment ID</dt>
                    <dd className="mono">{lastExperiment.id}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd>{lastExperiment.status ?? "completed"}</dd>
                  </div>
                </dl>
                <p className="muted-meta">
                  Switch to the Leaderboard tab to inspect ranking and trades.
                </p>
              </div>
            ) : (
              <p className="muted-meta">
                Start a backtest or bounded search to inspect live progress.
              </p>
            )}
          </div>
        </section>
      </div>
    </section>
  );
}
