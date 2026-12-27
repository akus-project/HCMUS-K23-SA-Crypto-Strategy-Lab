import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { News } from "./News";

const classified = (label: string, score: number) => ({
  label,
  score,
  confidence: 0.8,
  model_version: "ProsusAI/finbert@pinned",
  score_mapping_version: "v1",
  created_at: "2026-12-16T12:00:00Z",
});
const articles = [
  {
    id: "positive",
    title: "Bitcoin custody announcement",
    content: "Stored positive summary.",
    sentiment: classified("POSITIVE", 0.6),
  },
  {
    id: "negative",
    title: "Bitcoin risk statement",
    content: "Stored negative summary.",
    sentiment: classified("NEGATIVE", -0.4),
  },
  {
    id: "missing",
    title: "Bitcoin unclassified notice",
    content: "Stored unclassified summary.",
    sentiment: null,
  },
].map((article) => ({
  ...article,
  source: "SEC Press Releases",
  url: "https://www.sec.gov/news/test",
  published_at: "2026-12-16T11:45:00Z",
  crawl_time: "2026-12-16T11:50:00Z",
  related_coins: ["BTCUSDT"],
}));
const news = {
  coin: "BTCUSDT",
  window_seconds: 86400,
  as_of_time: "2026-12-16T12:00:00Z",
  total_count: 3,
  unclassified_count: 1,
  last_crawl_time: "2026-12-16T11:50:00Z",
  items: articles,
};
const snapshot = {
  coin: "BTCUSDT",
  window_seconds: 86400,
  as_of_time: "2026-12-16T12:00:00Z",
  created_at: "2026-12-16T12:00:00Z",
  score: 0.1,
  label: "POSITIVE",
  item_count: 2,
  model_version: "ProsusAI/finbert@pinned",
  score_mapping_version: "v1",
  input_hash: "verified-input-hash",
  distribution: {
    positive_count: 1,
    neutral_count: 0,
    negative_count: 1,
    positive_pct: 50,
    neutral_pct: 0,
    negative_pct: 50,
  },
};
const response = (value: unknown) => new Response(JSON.stringify(value));

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) =>
      Promise.resolve(
        response(String(input).startsWith("/api/news") ? news : snapshot),
      ),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("requests and displays the 24-hour news window", async () => {
  render(<News />);
  await screen.findByRole("article", {
    name: "Bitcoin custody announcement",
  });
  expect(vi.mocked(fetch).mock.calls.map(([input]) => String(input))).toEqual(
    expect.arrayContaining([
      "/api/news?coin=BTCUSDT&limit=50&window=86400",
      "/api/sentiment?coin=BTCUSDT&window=86400",
    ]),
  );
  expect(screen.getByText("BTCUSDT, 24h window")).toBeVisible();
  expect(screen.getByText(/full 24h window/)).toBeVisible();
});

it("shows stored articles, signed scores, confidence, and pinned snapshot provenance", async () => {
  render(<News />);
  expect(screen.getByRole("status")).toHaveTextContent("Loading news");
  const card = await screen.findByRole("article", {
    name: "Bitcoin custody announcement",
  });
  expect(card).toHaveTextContent("Stored positive summary.");
  expect(card).toHaveTextContent("Confidence 0.80");
  expect(card).toHaveTextContent("Positive +0.60");
  expect(card).toHaveTextContent("ProsusAI/finbert@pinned");
  const link = within(card).getByRole("link", { name: "Read article" });
  expect(link).toHaveAttribute("href", "https://www.sec.gov/news/test");
  expect(link).toHaveAttribute("target", "_blank");
  expect(screen.getByText(/Aggregate Positive \+0.10/)).toBeVisible();
  expect(
    screen.getByRole("button", { name: /Positive 1.*50/ }),
  ).toHaveAttribute("aria-pressed", "false");
});

it("filters articles without changing the server snapshot and keeps missing classifications explicit", async () => {
  render(<News />);
  await screen.findByRole("article", {
    name: "Bitcoin custody announcement",
  });
  fireEvent.click(screen.getByRole("button", { name: /Negative 1/ }));
  expect(
    screen.getByRole("article", { name: "Bitcoin risk statement" }),
  ).toHaveTextContent("Stored negative summary.");
  expect(
    screen.queryByRole("article", { name: "Bitcoin custody announcement" }),
  ).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Unclassified 1/ }));
  const card = screen.getByRole("article", {
    name: "Bitcoin unclassified notice",
  });
  expect(card).toHaveTextContent("Stored unclassified summary.");
  expect(card).toHaveTextContent("Unclassified");
  expect(within(card).queryByText(/^Confidence \d/)).not.toBeInTheDocument();
  expect(screen.getByText(/Aggregate Positive \+0.10/)).toBeVisible();
});

it("recovers from a failed read and does not fabricate a neutral snapshot", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(new Response("", { status: 503 }));
  render(<News />);
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "News unavailable",
  );
  expect(screen.queryByText(/Aggregate/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Retry news" }));
  expect(
    await screen.findByRole("article", {
      name: "Bitcoin custody announcement",
    }),
  ).toHaveTextContent("Stored positive summary.");
});

it("shows an empty result without an article or invented classification", async () => {
  vi.mocked(fetch).mockImplementation((input) =>
    Promise.resolve(
      response(
        String(input).startsWith("/api/news")
          ? {
              ...news,
              items: [],
              total_count: 0,
              unclassified_count: 0,
              last_crawl_time: null,
            }
          : {
              ...snapshot,
              item_count: 0,
              score: 0,
              label: "NEUTRAL",
              distribution: {
                positive_count: 0,
                neutral_count: 0,
                negative_count: 0,
                positive_pct: 0,
                neutral_pct: 0,
                negative_pct: 0,
              },
            },
      ),
    ),
  );
  render(<News />);
  expect(await screen.findByText("No news in this window.")).toBeVisible();
  expect(screen.queryByRole("article")).not.toBeInTheDocument();
});

it("aborts pending reads on unmount and restores focus after closing Pipeline", async () => {
  const view = render(<News />);
  await screen.findByRole("article", {
    name: "Bitcoin custody announcement",
  });
  const pipeline = screen.getByRole("button", { name: "Pipeline" });
  fireEvent.click(pipeline);
  const drawer = screen.getByRole("region", { name: "News pipeline" });
  expect(within(drawer).getByText("3")).toBeVisible();
  fireEvent.keyDown(drawer, { key: "Escape" });
  expect(pipeline).toHaveFocus();
  const signal = vi.mocked(fetch).mock.calls[0][1]?.signal;
  view.unmount();
  expect(signal?.aborted).toBe(true);
});

it("does not apply responses from a disposed view", async () => {
  let finish!: (value: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(
    () => new Promise((resolve) => (finish = resolve)),
  );
  const view = render(<News />);
  view.unmount();
  await act(async () => finish(response(news)));
  await waitFor(() =>
    expect(screen.queryByRole("article")).not.toBeInTheDocument(),
  );
});

it("paginates articles when there are more than 9 items", async () => {
  const manyItems = Array.from({ length: 12 }, (_, index) => ({
    ...articles[0],
    id: `item-${index + 1}`,
    title: `Bitcoin story ${index + 1}`,
  }));
  vi.mocked(fetch).mockImplementation((input) =>
    Promise.resolve(
      response(
        String(input).startsWith("/api/news")
          ? { ...news, items: manyItems, total_count: 12 }
          : snapshot,
      ),
    ),
  );
  render(<News />);
  await screen.findByRole("article", { name: "Bitcoin story 1" });
  expect(screen.getAllByRole("article")).toHaveLength(9);
  expect(screen.getByText("Page 1 of 2")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getAllByRole("article")).toHaveLength(3);
  expect(screen.getByText("Page 2 of 2")).toBeVisible();
});

it("persists the selected time range across remounts", async () => {
  const view = render(<News />);
  await screen.findByRole("article", { name: "Bitcoin custody announcement" });

  fireEvent.click(screen.getByRole("button", { name: "24h" }));
  await waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      "/api/news?coin=BTCUSDT&limit=50&window=86400",
      expect.objectContaining({ cache: "no-store" }),
    ),
  );
  view.unmount();

  vi.mocked(fetch).mockClear();
  render(<News />);
  await waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      "/api/news?coin=BTCUSDT&limit=50&window=86400",
      expect.objectContaining({ cache: "no-store" }),
    ),
  );
  expect(screen.getByRole("button", { name: "24h" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});
