import { useEffect, useRef, useState } from "react";

import { ExternalLink } from "lucide-react";

import { readJson } from "../api";
import { researchFetch as fetch } from "../syntheticAuth";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

type Label = "POSITIVE" | "NEUTRAL" | "NEGATIVE";
type Filter = "all" | Label | "unclassified";

function sentimentClass(sentimentLabel: Label | null | undefined): string {
  if (sentimentLabel === "POSITIVE") return "pos-text";
  if (sentimentLabel === "NEGATIVE") return "neg-text";
  return "";
}
function providerClass(source: string): string {
  const normalized = source.trim().toLowerCase();
  if (normalized.includes("coindesk"))
    return "provider-badge provider-coindesk";
  if (normalized.includes("cointelegraph"))
    return "provider-badge provider-cointelegraph";
  if (normalized.includes("sec")) return "provider-badge provider-sec";
  return "provider-badge provider-default";
}
interface Classification {
  label: Label;
  score: number;
  confidence: number;
  model_version: string;
  score_mapping_version: string;
}
interface Article {
  id: string;
  source: string;
  title: string;
  content: string;
  url: string;
  published_at: string;
  crawl_time: string;
  related_coins: string[];
  sentiment: Classification | null;
}
interface NewsWindow {
  coin: string;
  window_seconds: number;
  as_of_time: string;
  total_count: number;
  unclassified_count: number;
  last_crawl_time: string | null;
  items: Article[];
}
interface Snapshot {
  coin: string;
  window_seconds: number;
  as_of_time: string;
  created_at: string;
  label: Label;
  score: number;
  item_count: number;
  model_version: string;
  score_mapping_version: string;
  input_hash: string;
  distribution: {
    positive_count: number;
    neutral_count: number;
    negative_count: number;
    positive_pct: number;
    neutral_pct: number;
    negative_pct: number;
  };
}

function label(value: Label): string {
  return value[0] + value.slice(1).toLowerCase();
}
function score(value: number): string {
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(2)}`;
}
function time(value: string): string {
  return `${new Date(value).toISOString().slice(11, 16)} UTC`;
}

const WINDOW_OPTIONS = [
  { label: "1h", seconds: 3600 },
  { label: "6h", seconds: 21600 },
  { label: "24h", seconds: 86400 },
  { label: "7d", seconds: 604800 },
  { label: "30d", seconds: 2592000 },
] as const;
const NEWS_WINDOW_SECONDS = 86400;
const WINDOW_STORAGE_KEY = "csl.news.windowSeconds";
const PAGE_SIZE = 9;

function loadSavedWindowSeconds(): number {
  try {
    const raw = window.localStorage.getItem(WINDOW_STORAGE_KEY);
    if (!raw) return NEWS_WINDOW_SECONDS;
    const parsed = Number(raw);
    if (WINDOW_OPTIONS.some((option) => option.seconds === parsed)) {
      return parsed;
    }
  } catch {
    // Ignore storage access errors in restricted environments.
  }
  return NEWS_WINDOW_SECONDS;
}

export function News() {
  const [data, setData] = useState<{
    news: NewsWindow;
    snapshot: Snapshot;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [windowSeconds, setWindowSeconds] = useState<number>(
    loadSavedWindowSeconds,
  );
  const [filter, setFilter] = useState<Filter>("all");
  const [page, setPage] = useState(1);
  const [pipelineOpen, setPipelineOpen] = useState(false);
  const pipelineTrigger = useRef<HTMLButtonElement>(null);
  const pipelineClose = useRef<HTMLButtonElement>(null);
  const activeWindowLabel =
    WINDOW_OPTIONS.find((option) => option.seconds === windowSeconds)?.label ??
    `${Math.round(windowSeconds / 3600)}h`;

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    if (attempt > 0) setData(null);
    void Promise.all([
      fetch(`/api/news?coin=BTCUSDT&limit=50&window=${windowSeconds}`, {
        signal: controller.signal,
        cache: "no-store",
      }).then(readJson<NewsWindow>),
      fetch(`/api/sentiment?coin=BTCUSDT&window=${windowSeconds}`, {
        signal: controller.signal,
        cache: "no-store",
      }).then(readJson<Snapshot>),
    ])
      .then(([news, snapshot]) => {
        if (controller.signal.aborted) return;
        if (
          !Array.isArray(news.items) ||
          news.coin !== "BTCUSDT" ||
          snapshot.coin !== news.coin ||
          snapshot.window_seconds !== news.window_seconds
        ) {
          throw new Error("The news response did not match this context.");
        }
        setData({ news, snapshot });
        setLoading(false);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setData(null);
          setLoading(false);
          setError(
            cause instanceof Error
              ? cause.message
              : "The news service could not be reached.",
          );
        }
      });
    return () => controller.abort();
  }, [attempt, windowSeconds]);

  useEffect(() => {
    if (pipelineOpen) pipelineClose.current?.focus();
  }, [pipelineOpen]);

  function closePipeline() {
    setPipelineOpen(false);
    pipelineTrigger.current?.focus();
  }
  const visible =
    data?.news.items.filter(
      (item) =>
        filter === "all" ||
        (filter === "unclassified"
          ? item.sentiment === null
          : item.sentiment?.label === filter),
    ) ?? [];
  const totalPages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageItems = visible.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );
  const distribution = data?.snapshot.distribution;
  const filters: { value: Filter; name: string; count?: string }[] = [
    { value: "all", name: "All", count: data?.news.total_count.toString() },
    {
      value: "POSITIVE",
      name: "Positive",
      count:
        distribution &&
        `${distribution.positive_count} / ${distribution.positive_pct.toFixed(1)}%`,
    },
    {
      value: "NEUTRAL",
      name: "Neutral",
      count:
        distribution &&
        `${distribution.neutral_count} / ${distribution.neutral_pct.toFixed(1)}%`,
    },
    {
      value: "NEGATIVE",
      name: "Negative",
      count:
        distribution &&
        `${distribution.negative_count} / ${distribution.negative_pct.toFixed(1)}%`,
    },
    {
      value: "unclassified",
      name: "Unclassified",
      count: data?.news.unclassified_count.toString(),
    },
  ];

  return (
    <main className="content news-content">
      <div className="view-heading">
        <h1>News</h1>
        <div className="news-context">
          <span>BTCUSDT, {activeWindowLabel} window</span>
          <div className="filter-tabs" role="group" aria-label="Time range">
            {WINDOW_OPTIONS.map((option) => (
              <button
                key={option.seconds}
                className={`filter-tab${windowSeconds === option.seconds ? " active" : ""}`}
                type="button"
                aria-pressed={windowSeconds === option.seconds}
                onClick={() => {
                  setWindowSeconds(option.seconds);
                  setPage(1);
                  try {
                    window.localStorage.setItem(
                      WINDOW_STORAGE_KEY,
                      String(option.seconds),
                    );
                  } catch {
                    // Ignore storage access errors in restricted environments.
                  }
                }}
              >
                {option.label}
              </button>
            ))}
          </div>
          <Button
            type="button"
            size="sm"
            ref={pipelineTrigger}
            aria-expanded={pipelineOpen}
            aria-controls="news-pipeline"
            disabled={!data}
            onClick={() => setPipelineOpen(!pipelineOpen)}
          >
            Pipeline
          </Button>
        </div>
      </div>
      {!data && !error && <p role="status">Loading news…</p>}
      {error && (
        <div className="news-error" role="alert">
          <h2>News unavailable</h2>
          <p>{error}</p>
          <Button
            type="button"
            onClick={() => setAttempt((current) => current + 1)}
          >
            Retry news
          </Button>
        </div>
      )}
      {data && (
        <>
          <div className="news-filter">
            <div
              className="filter-tabs"
              role="group"
              aria-label="Sentiment filter"
            >
              {filters.map((item) => (
                <button
                  key={item.value}
                  className={`filter-tab${filter === item.value ? " active" : ""}`}
                  type="button"
                  aria-pressed={filter === item.value}
                  onClick={() => {
                    setFilter(item.value);
                    setPage(1);
                  }}
                >
                  {item.name} <span className="filter-count">{item.count}</span>
                </button>
              ))}
            </div>
            <div className="news-snapshot">
              <span>Snapshot {time(data.snapshot.created_at)}</span>
              <span className={sentimentClass(data.snapshot.label)}>
                Aggregate {label(data.snapshot.label)}{" "}
                {score(data.snapshot.score)}
              </span>
            </div>
          </div>
          <p className="news-scope">
            Percentages cover classified articles in the full{" "}
            {activeWindowLabel} window.{" "}
            {data.news.items.length < data.news.total_count &&
              `Showing the ${data.news.items.length} most recent of ${data.news.total_count} stored articles.`}
          </p>
          {data.news.total_count === 0 ? (
            <p className="news-empty">No news in this window.</p>
          ) : visible.length === 0 ? (
            <p className="news-empty">No articles match this filter.</p>
          ) : (
            <>
              <section
                key={`${data.news.window_seconds}-${filter}-${currentPage}`}
                className={`news-cards-grid${loading ? " is-loading" : ""}`}
                aria-label="Articles"
              >
                {pageItems.map((item) => {
                  const summaryText = item.content
                    ? new DOMParser()
                        .parseFromString(item.content, "text/html")
                        .body.textContent?.trim() ||
                      "No summary was supplied by the source."
                    : "No summary was supplied by the source.";
                  const badgeVariant =
                    item.sentiment?.label === "POSITIVE"
                      ? "positive"
                      : item.sentiment?.label === "NEGATIVE"
                        ? "negative"
                        : "default";
                  return (
                    <article
                      key={item.id}
                      className="news-card"
                      aria-label={item.title}
                    >
                      <div className="news-card-header">
                        <div className="article-meta">
                          <span className={providerClass(item.source)}>
                            {item.source}
                          </span>
                          <time dateTime={item.published_at}>
                            {time(item.published_at)}
                          </time>
                        </div>
                        <Badge variant={badgeVariant}>
                          {item.sentiment
                            ? `${label(item.sentiment.label)} ${score(item.sentiment.score)}`
                            : "Unclassified"}
                        </Badge>
                      </div>
                      <h2 className="news-card-title">{item.title}</h2>
                      <p className="news-card-summary">{summaryText}</p>
                      <div className="reader-meta">
                        {item.sentiment ? (
                          <>
                            <span>
                              Confidence {item.sentiment.confidence.toFixed(2)}
                            </span>
                            <span>Model {item.sentiment.model_version}</span>
                            <span>
                              Mapping {item.sentiment.score_mapping_version}
                            </span>
                          </>
                        ) : (
                          <span>
                            Unclassified · classification pending or unavailable
                          </span>
                        )}
                      </div>
                      <div className="news-card-footer">
                        <span className="article-meta">
                          {item.related_coins.join(" · ")}
                        </span>
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noreferrer"
                          className="news-card-link"
                        >
                          Read article{" "}
                          <ExternalLink
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                        </a>
                      </div>
                    </article>
                  );
                })}
              </section>
              {totalPages > 1 && (
                <nav className="news-pagination" aria-label="News pages">
                  <Button
                    type="button"
                    size="sm"
                    disabled={currentPage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <span className="news-pagination-info">
                    Page {currentPage} of {totalPages}
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    disabled={currentPage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </Button>
                </nav>
              )}
            </>
          )}
          {pipelineOpen && (
            <aside
              id="news-pipeline"
              className="news-pipeline"
              role="region"
              aria-label="News pipeline"
              onKeyDown={(event) => {
                if (event.key === "Escape") closePipeline();
              }}
            >
              <div className="inspector-head">
                <h2>Pipeline</h2>
                <Button
                  type="button"
                  size="sm"
                  ref={pipelineClose}
                  onClick={closePipeline}
                >
                  Close pipeline
                </Button>
              </div>
              <dl>
                <dt>Stored in this window</dt>
                <dd>{data.news.total_count}</dd>
                <dt>Classified</dt>
                <dd>{data.snapshot.item_count}</dd>
                <dt>Unclassified</dt>
                <dd>{data.news.unclassified_count}</dd>
                <dt>Last observed crawl</dt>
                <dd>
                  {data.news.last_crawl_time
                    ? time(data.news.last_crawl_time)
                    : "No collection recorded in this window"}
                </dd>
                <dt>Model</dt>
                <dd>{data.snapshot.model_version}</dd>
                <dt>Mapping</dt>
                <dd>{data.snapshot.score_mapping_version}</dd>
                <dt>Snapshot inputs</dt>
                <dd>{data.snapshot.input_hash}</dd>
              </dl>
              <p>
                Collection and inference run separately from these stored
                results. Live provider and model health are not reported here.
              </p>
            </aside>
          )}
        </>
      )}
    </main>
  );
}
