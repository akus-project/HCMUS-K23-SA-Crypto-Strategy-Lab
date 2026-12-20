import { useEffect, useRef, useState } from "react";

import { readJson } from "../api";
import { Button } from "./ui/button";

type Label = "POSITIVE" | "NEUTRAL" | "NEGATIVE";
type Filter = "all" | Label | "unclassified";

function sentimentClass(sentimentLabel: Label | null | undefined): string {
  if (sentimentLabel === "POSITIVE") return "pos-text";
  if (sentimentLabel === "NEGATIVE") return "neg-text";
  return "";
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

export function News() {
  const [data, setData] = useState<{
    news: NewsWindow;
    snapshot: Snapshot;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pipelineOpen, setPipelineOpen] = useState(false);
  const pipelineTrigger = useRef<HTMLButtonElement>(null);
  const pipelineClose = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setData(null);
    void Promise.all([
      fetch("/api/news?coin=BTCUSDT&limit=50", {
        signal: controller.signal,
        cache: "no-store",
      }).then(readJson<NewsWindow>),
      fetch("/api/sentiment?coin=BTCUSDT&window=3600", {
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
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted)
          setError(
            cause instanceof Error
              ? cause.message
              : "The news service could not be reached.",
          );
      });
    return () => controller.abort();
  }, [attempt]);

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
  const selected =
    visible.find((item) => item.id === selectedId) ?? visible[0] ?? null;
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
          <span>BTCUSDT, 1h window</span>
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
                    setSelectedId(null);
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
            Percentages cover classified articles in the full 1h window.{" "}
            {data.news.items.length < data.news.total_count &&
              `Showing the ${data.news.items.length} most recent of ${data.news.total_count} stored articles.`}
          </p>
          {data.news.total_count === 0 ? (
            <p className="news-empty">No news in this window.</p>
          ) : (
            <div className="news-grid">
              <section className="article-list" aria-label="Articles">
                {visible.length === 0 && <p>No articles match this filter.</p>}
                {visible.map((item) => (
                  <button
                    type="button"
                    key={item.id}
                    aria-label={item.title}
                    aria-pressed={selected?.id === item.id}
                    className={`article-row${selected?.id === item.id ? " selected" : ""}`}
                    onClick={() => setSelectedId(item.id)}
                  >
                    <span className="article-meta">
                      <span>{item.source}</span>
                      <time dateTime={item.published_at}>
                        {time(item.published_at)}
                      </time>
                    </span>
                    <span className="article-title">{item.title}</span>
                    <span
                      className={`article-sentiment ${sentimentClass(item.sentiment?.label)}`}
                    >
                      {item.sentiment
                        ? `${label(item.sentiment.label)} ${score(item.sentiment.score)}`
                        : "Unclassified"}
                    </span>
                  </button>
                ))}
              </section>
              {selected && (
                <article className="reader" aria-label="Article">
                  <div className="reader-kicker">
                    <a href={selected.url} target="_blank" rel="noreferrer">
                      {selected.source}
                    </a>
                    <time dateTime={selected.published_at}>
                      {time(selected.published_at)}
                    </time>
                    <span>RSS summary</span>
                  </div>
                  <h2>{selected.title}</h2>
                  <div className="reader-meta">
                    <span>{selected.related_coins.join(" · ")}</span>
                    {selected.sentiment ? (
                      <>
                        <span
                          className={sentimentClass(selected.sentiment.label)}
                        >
                          {label(selected.sentiment.label)}{" "}
                          {score(selected.sentiment.score)}
                        </span>
                        <span>
                          Confidence {selected.sentiment.confidence.toFixed(2)}
                        </span>
                        <span>Model {selected.sentiment.model_version}</span>
                        <span>
                          Mapping {selected.sentiment.score_mapping_version}
                        </span>
                      </>
                    ) : (
                      <span>
                        Unclassified · classification pending or unavailable
                      </span>
                    )}
                  </div>
                  <div className="reader-body">
                    <p>
                      {selected.content
                        ? new DOMParser().parseFromString(
                            selected.content,
                            "text/html",
                          ).body.textContent
                        : "No summary was supplied by the source."}
                    </p>
                  </div>
                  <details className="reader-explanation">
                    <summary>About this classification</summary>
                    <p>
                      The signed score expresses sentiment direction. Confidence
                      measures certainty in the assigned label. Unclassified
                      articles remain outside the classified distribution.
                    </p>
                    <p>
                      Published {new Date(selected.published_at).toISOString()}{" "}
                      · Collected {new Date(selected.crawl_time).toISOString()}
                    </p>
                  </details>
                </article>
              )}
            </div>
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
