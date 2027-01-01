// @vitest-environment node

import {
  createServer as createHttpServer,
  request as requestHttp,
} from "node:http";
import { createHash } from "node:crypto";
import { connect } from "node:net";

import { afterEach, describe, expect, it, vi } from "vitest";

import { createWebServer } from "../server.mjs";

const servers = [];
const connections = new Map();

async function listen(server) {
  servers.push(server);
  const sockets = new Set();
  connections.set(server, sockets);
  server.on("connection", (socket) => {
    sockets.add(socket);
    socket.on("close", () => sockets.delete(socket));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return server.address().port;
}

afterEach(async () => {
  await Promise.all(
    servers.splice(0).map((server) => {
      for (const socket of connections.get(server) ?? []) socket.destroy();
      return new Promise((resolve, reject) =>
        server.close((error) => (error ? reject(error) : resolve())),
      );
    }),
  );
  connections.clear();
  vi.unstubAllEnvs();
});

describe("same-origin API routing", () => {
  it("forwards one Bearer token to an allowlisted REST route without forwarding cookies", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push({
        authorization: request.headers.authorization,
        cookie: request.headers.cookie,
      });
      response.writeHead(200).end("{}");
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const origin = `http://127.0.0.1:${webPort}`;

    const response = await fetch(`${origin}/api/experiments`, {
      headers: {
        Authorization: "Bearer synthetic-access",
        Cookie: "session=ignored",
        Origin: origin,
      },
    });

    expect(response.status).toBe(200);
    expect(received).toEqual([
      { authorization: "Bearer synthetic-access", cookie: undefined },
    ]);
  });

  it.each([
    { Authorization: "Basic test" },
    { Authorization: "Bearer " },
    { Authorization: "too-long" },
    {
      Authorization: "Bearer synthetic-access",
      Origin: "https://attacker.invalid",
    },
  ])(
    "rejects unsafe browser credentials before proxying: %j",
    async (headers) => {
      const received = [];
      const api = createHttpServer((request, response) => {
        received.push(request.url);
        response.writeHead(200).end("{}");
      });
      const apiPort = await listen(api);
      const webPort = await listen(
        createWebServer(`http://127.0.0.1:${apiPort}`),
      );
      const requestHeaders =
        headers.Authorization === "too-long"
          ? { Authorization: `Bearer ${"a".repeat(8193)}` }
          : headers;
      const response = await fetch(
        `http://127.0.0.1:${webPort}/api/experiments`,
        { headers: requestHeaders },
      );
      expect(response.status).toBe(403);
      expect(received).toEqual([]);
    },
  );

  it.each([
    ["POST", "/api/search-runs", 202, "queued"],
    [
      "GET",
      "/api/search-runs/11111111-1111-4111-8111-111111111142",
      200,
      "queued",
    ],
    [
      "GET",
      "/api/search-runs/ABCDEF01-ABCD-4ABC-8ABC-ABCDEF012345",
      200,
      "queued",
    ],
    [
      "POST",
      "/api/search-runs/11111111-1111-4111-8111-111111111142/pause",
      200,
      "paused",
    ],
    [
      "POST",
      "/api/search-runs/11111111-1111-4111-8111-111111111142/resume",
      200,
      "running",
    ],
  ])("forwards search control %s %s", async (method, path, status, state) => {
    const received = [];
    const api = createHttpServer(async (request, response) => {
      let body = "";
      for await (const chunk of request) body += chunk;
      received.push({
        method: request.method,
        url: request.url,
        contentType: request.headers["content-type"],
        body,
      });
      response.writeHead(status, { "Content-Type": "application/json" });
      response.end(
        JSON.stringify({
          id: "11111111-1111-4111-8111-111111111142",
          state,
        }),
      );
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const body =
      method === "POST" ? '{"seed":42,"max_candidates":11}' : undefined;

    const response = await fetch(`http://127.0.0.1:${webPort}${path}`, {
      method,
      headers: { "Content-Type": "application/json" },
      body,
    });

    expect(response.status).toBe(status);
    expect(await response.json()).toEqual({
      id: "11111111-1111-4111-8111-111111111142",
      state,
    });
    expect(received).toEqual([
      { method, url: path, contentType: "application/json", body: body ?? "" },
    ]);
  });

  it("keeps the created run ID across status, pause and resume without a second start", async () => {
    const received = [];
    const id = "11111111-1111-4111-8111-111111111142";
    const api = createHttpServer((request, response) => {
      received.push(`${request.method} ${request.url}`);
      request.resume();
      response.writeHead(request.url === "/api/search-runs" ? 202 : 200, {
        "Content-Type": "application/json",
      });
      response.end(JSON.stringify({ id }));
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const origin = `http://127.0.0.1:${webPort}`;
    const started = await fetch(`${origin}/api/search-runs`, {
      method: "POST",
    });
    expect(started.status).toBe(202);
    const run = await started.json();
    for (const [method, suffix] of [
      ["GET", ""],
      ["POST", "/pause"],
      ["POST", "/resume"],
    ]) {
      const response = await fetch(
        `${origin}/api/search-runs/${run.id}${suffix}`,
        {
          method,
        },
      );
      expect(response.status).toBe(200);
      expect((await response.json()).id).toBe(id);
    }
    expect(received).toEqual([
      "POST /api/search-runs",
      `GET /api/search-runs/${id}`,
      `POST /api/search-runs/${id}/pause`,
      `POST /api/search-runs/${id}/resume`,
    ]);
  });

  it.each([
    "/api/strategies",
    "/api/strategy-definitions?limit=25",
    "/api/experiments?symbol=BTCUSDT&timeframe=5m&start=2026-01-01T00%3A00%3A00%2B00%3A00&limit=10",
  ])(
    "forwards the research read %s without changing its query",
    async (path) => {
      const received = [];
      const api = createHttpServer((request, response) => {
        received.push({ method: request.method, url: request.url });
        response.writeHead(200, { "Content-Type": "application/json" });
        response.end('{"stored":true}');
      });
      const apiPort = await listen(api);
      const webPort = await listen(
        createWebServer(`http://127.0.0.1:${apiPort}`),
      );

      const response = await fetch(`http://127.0.0.1:${webPort}${path}`);

      expect(response.status).toBe(200);
      expect(await response.json()).toEqual({ stored: true });
      expect(received).toEqual([{ method: "GET", url: path }]);
    },
  );

  it.each([
    ["/api/strategy-definitions", 201],
    ["/api/experiments", 200],
  ])("forwards JSON creation at %s", async (path, status) => {
    const received = [];
    const body =
      '{"name":"MA α","parameters":{"fast_period":8,"slow_period":21}}';
    const api = createHttpServer(async (request, response) => {
      let incoming = "";
      for await (const chunk of request) incoming += chunk;
      received.push({
        method: request.method,
        url: request.url,
        contentType: request.headers["content-type"],
        accept: request.headers.accept,
        body: incoming,
      });
      response.writeHead(status, { "Content-Type": "application/json" });
      response.end('{"id":"11111111-1111-4111-8111-111111111142"}');
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );

    const response = await fetch(`http://127.0.0.1:${webPort}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        Accept: "application/json",
      },
      body,
    });

    expect(response.status).toBe(status);
    expect(response.headers.get("content-type")).toBe("application/json");
    expect(await response.json()).toEqual({
      id: "11111111-1111-4111-8111-111111111142",
    });
    expect(received).toEqual([
      {
        method: "POST",
        url: path,
        contentType: "application/json; charset=utf-8",
        accept: "application/json",
        body,
      },
    ]);
  });

  it.each([400, 422, 503])(
    "preserves upstream %i validation or availability details on a write",
    async (status) => {
      const body =
        '{"detail":[{"loc":["body","strategy_version"],"msg":"Field required","type":"missing"}]}';
      const api = createHttpServer((request, response) => {
        request.resume();
        response.writeHead(status, { "Content-Type": "application/json" });
        response.end(body);
      });
      const apiPort = await listen(api);
      const webPort = await listen(
        createWebServer(`http://127.0.0.1:${apiPort}`),
      );

      const response = await fetch(
        `http://127.0.0.1:${webPort}/api/experiments`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        },
      );

      expect(response.status).toBe(status);
      expect(response.headers.get("content-type")).toBe("application/json");
      expect(await response.text()).toBe(body);
    },
  );

  it("forwards news and sentiment reads while rejecting their write methods", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push(request.url);
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end('{"stored":true}');
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    for (const path of [
      "/api/news?coin=BTCUSDT&limit=50",
      "/api/sentiment?coin=BTCUSDT&window=3600",
      "/api/sentiment/distribution?coin=BTCUSDT&window=3600",
    ]) {
      expect(
        await (await fetch(`http://127.0.0.1:${webPort}${path}`)).json(),
      ).toEqual({ stored: true });
      expect(
        (await fetch(`http://127.0.0.1:${webPort}${path}`, { method: "POST" }))
          .status,
      ).toBe(405);
    }
    expect(received).toHaveLength(3);
  });

  it("forwards experiment reads and creation without opening other experiment writes", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push({
        method: request.method,
        url: request.url,
        contentType: request.headers["content-type"],
      });
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end('{"id":"experiment-id"}');
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );

    const created = await fetch(`http://127.0.0.1:${webPort}/api/experiments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: "BTCUSDT" }),
    });
    const collectionRead = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments`,
    );
    const unrelatedWrite = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments/fixture-id`,
      { method: "POST" },
    );

    expect(created.status).toBe(200);
    expect(await created.json()).toEqual({ id: "experiment-id" });
    expect(collectionRead.status).toBe(200);
    expect(unrelatedWrite.status).toBe(405);
    expect(received).toEqual([
      {
        method: "POST",
        url: "/api/experiments",
        contentType: "application/json",
      },
      {
        method: "GET",
        url: "/api/experiments",
        contentType: undefined,
      },
    ]);
  });

  it("forwards candle history through the API service", async () => {
    let received;
    const api = createHttpServer((request, response) => {
      received = { method: request.method, url: request.url };
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end('[{"symbol":"BTCUSDT"}]');
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const response = await fetch(
      `http://127.0.0.1:${webPort}/api/candles?symbol=BTCUSDT&timeframe=5m`,
    );

    expect(response.status).toBe(200);
    expect(await response.json()).toEqual([{ symbol: "BTCUSDT" }]);
    expect(received).toEqual({
      method: "GET",
      url: "/api/candles?symbol=BTCUSDT&timeframe=5m",
    });
  });

  it("forwards the existing leaderboard and experiment reads only", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push({ method: request.method, url: request.url });
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end("[]");
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);
    const leaderboard = await fetch(
      `http://127.0.0.1:${webPort}/api/leaderboard?symbol=BTCUSDT&timeframe=5m&start=2026-01-01&end=2026-03-31`,
    );
    const experiment = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments/fixture-id`,
    );
    const trades = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments/fixture-id/trades`,
    );
    const tradeWrite = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments/fixture-id/trades`,
      { method: "POST" },
    );
    const write = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments/fixture-id`,
      { method: "POST" },
    );
    const unrelated = await fetch(`http://127.0.0.1:${webPort}/api/unapproved`);

    expect(leaderboard.status).toBe(200);
    expect(experiment.status).toBe(200);
    expect(trades.status).toBe(200);
    expect(tradeWrite.status).toBe(405);
    expect(write.status).toBe(405);
    expect(unrelated.status).toBe(404);
    expect(received).toEqual([
      {
        method: "GET",
        url: "/api/leaderboard?symbol=BTCUSDT&timeframe=5m&start=2026-01-01&end=2026-03-31",
      },
      { method: "GET", url: "/api/experiments/fixture-id" },
      { method: "GET", url: "/api/experiments/fixture-id/trades" },
    ]);
  });

  it("forwards only the selected trace request, status, and page routes", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push({ method: request.method, url: request.url });
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end('{"status":"available"}');
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);
    const trace = `/api/experiments/11111111-1111-4111-8111-111111111142/trace`;

    const requested = await fetch(`http://127.0.0.1:${webPort}${trace}`, {
      method: "POST",
    });
    const status = await fetch(`http://127.0.0.1:${webPort}${trace}`);
    const page = await fetch(`http://127.0.0.1:${webPort}${trace}/pages/25`);
    const writePage = await fetch(
      `http://127.0.0.1:${webPort}${trace}/pages/25`,
      { method: "POST" },
    );
    const malformedPage = await fetch(
      `http://127.0.0.1:${webPort}${trace}/pages/-1`,
    );
    const unrelated = await fetch(
      `http://127.0.0.1:${webPort}${trace}/pages/1/extra`,
    );

    expect(requested.status).toBe(200);
    expect(status.status).toBe(200);
    expect(page.status).toBe(200);
    expect(writePage.status).toBe(405);
    expect(malformedPage.status).toBe(404);
    expect(unrelated.status).toBe(404);
    expect(received).toEqual([
      { method: "POST", url: `${trace}` },
      { method: "GET", url: `${trace}` },
      { method: "GET", url: `${trace}/pages/25` },
    ]);
  });

  it("does not proxy unrelated API routes or write methods", async () => {
    const api = createHttpServer((_request, response) => {
      response.writeHead(200).end("upstream reached");
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const unrelated = await fetch(`http://127.0.0.1:${webPort}/api/unapproved`);
    const wrongMethod = await fetch(`http://127.0.0.1:${webPort}/api/candles`, {
      method: "POST",
    });

    expect(unrelated.status).toBe(404);
    expect(wrongMethod.status).toBe(405);
  });

  it("rejects unsupported research methods before contacting the API", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push(request.url);
      response.writeHead(200).end();
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const run = "/api/search-runs/11111111-1111-4111-8111-111111111142";
    for (const [path, allowed] of [
      ["/api/strategies", "GET"],
      ["/api/strategy-definitions", "GET, POST"],
      ["/api/experiments", "GET, POST"],
      ["/api/search-runs", "POST"],
      [run, "GET"],
      [`${run}/pause`, "POST"],
      [`${run}/resume`, "POST"],
    ]) {
      for (const method of [
        "GET",
        "HEAD",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
      ]) {
        if (allowed.split(", ").includes(method)) continue;
        const response = await fetch(`http://127.0.0.1:${webPort}${path}`, {
          method,
        });
        expect(response.status, `${method} ${path}`).toBe(405);
        expect(response.headers.get("allow")).toBe(allowed);
      }
    }
    expect(received).toEqual([]);
  });

  it("keeps near-match paths and malformed run IDs closed without upstream calls", async () => {
    const received = [];
    const api = createHttpServer((request, response) => {
      received.push(request.url);
      response.writeHead(200).end();
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const run = "/api/search-runs/11111111-1111-4111-8111-111111111142";
    for (const path of [
      "/api/strategies/",
      "/api/strategies-extra",
      "/api/strategy-definitions/",
      "/api/strategy-definitions/11111111-1111-4111-8111-111111111142",
      "/api/experiments/",
      "/api/experiments-extra",
      "/api/search-runs/",
      "/api/search-runs-extra",
      "/api/search-runs/not-a-uuid",
      "/api/search-runs/11111111111141118111111111111142",
      "/api/search-runs/gggggggg-1111-4111-8111-111111111142",
      "/api/search-runs/%31%31%31%31%31%31%31%31-1111-4111-8111-111111111142",
      "/api/search-runs/not-a-uuid/pause",
      `${run}/`,
      `${run}/pause/`,
      `${run}/pause-extra`,
      `${run}/PAUSE`,
      `/api/SEARCH-RUNS/11111111-1111-4111-8111-111111111142`,
      `${run}/resume/extra`,
      `${run}/cancel`,
      `${run}/%70ause`,
      "/api/symbols",
      "/api/healthz",
    ]) {
      for (const [method, status] of [
        ["GET", 404],
        ["POST", 405],
      ]) {
        const response = await fetch(`http://127.0.0.1:${webPort}${path}`, {
          method,
        });
        expect(response.status, `${method} ${path}`).toBe(status);
      }
    }
    expect(received).toEqual([]);
  });

  it("returns 502 when the configured API is unavailable", async () => {
    const api = createHttpServer();
    await new Promise((resolve) => api.listen(0, "127.0.0.1", resolve));
    const apiPort = api.address().port;
    await new Promise((resolve) => api.close(resolve));
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );

    const response = await fetch(
      `http://127.0.0.1:${webPort}/api/experiments`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      },
    );

    expect(response.status).toBe(502);
  });

  it("returns 502 without retrying a write when the API disconnects", async () => {
    let attempts = 0;
    const api = createHttpServer((request) => {
      attempts += 1;
      request.socket.destroy();
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );

    const response = await fetch(
      `http://127.0.0.1:${webPort}/api/search-runs`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: '{"seed":42}',
      },
    );

    expect(response.status).toBe(502);
    expect(attempts).toBe(1);
  });

  it.each([false, true])(
    "bounds a research write without retrying when response headers were sent: %s",
    async (headersSent) => {
      let attempts = 0;
      const api = createHttpServer((request, response) => {
        attempts += 1;
        request.resume();
        if (headersSent) {
          response.writeHead(200);
          response.flushHeaders();
        }
      });
      const apiPort = await listen(api);
      const webPort = await listen(
        createWebServer(`http://127.0.0.1:${apiPort}`),
      );
      const startedAt = Date.now();

      const response = await fetch(
        `http://127.0.0.1:${webPort}/api/experiments`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
          signal: AbortSignal.timeout(8_000),
        },
      );

      expect(response.status).toBe(headersSent ? 200 : 504);
      expect(await response.text()).toBe("");
      expect(Date.now() - startedAt).toBeLessThan(7_000);
      expect(attempts).toBe(1);
    },
    9_000,
  );

  it.each([false, true])(
    "cancels the upstream write on a client disconnect during upload: %s",
    async (duringUpload) => {
      let attempts = 0;
      let markReceived;
      let markClosed;
      const received = new Promise((resolve) => {
        markReceived = resolve;
      });
      const closed = new Promise((resolve) => {
        markClosed = resolve;
      });
      const api = createHttpServer((request, response) => {
        attempts += 1;
        response.once("close", markClosed);
        request.resume();
        markReceived();
      });
      const apiPort = await listen(api);
      const webPort = await listen(
        createWebServer(`http://127.0.0.1:${apiPort}`),
      );
      const request = requestHttp({
        hostname: "127.0.0.1",
        port: webPort,
        path: "/api/strategy-definitions",
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      request.on("error", () => {});
      if (duringUpload) request.write('{"name":');
      else request.end("{}");
      await received;

      request.destroy();
      await closed;

      expect(attempts).toBe(1);
    },
  );

  it("keeps absolute-form candle requests on the configured API origin", async () => {
    const api = createHttpServer((_request, response) => {
      response.writeHead(200).end("configured API");
    });
    const malicious = createHttpServer((_request, response) => {
      response.writeHead(200).end("untrusted origin");
    });
    const apiPort = await listen(api);
    const maliciousPort = await listen(malicious);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const body = await new Promise((resolve, reject) => {
      const request = requestHttp({
        hostname: "127.0.0.1",
        port: webPort,
        method: "GET",
        path: `http://127.0.0.1:${maliciousPort}/api/candles`,
      });
      request.on("response", (response) => {
        let result = "";
        response.setEncoding("utf8");
        response.on("data", (chunk) => (result += chunk));
        response.on("end", () => resolve(result));
      });
      request.on("error", reject);
      request.end();
    });

    expect(body).toBe("configured API");
  });

  it("times out a REST request when the API accepts but never responds", async () => {
    const api = createHttpServer(() => {});
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const startedAt = Date.now();
    const response = await fetch(`http://127.0.0.1:${webPort}/api/candles`, {
      signal: AbortSignal.timeout(8_000),
    });

    expect(response.status).toBe(504);
    expect(Date.now() - startedAt).toBeLessThan(7_000);
  }, 9_000);

  it("bounds a REST response when the API stalls after its headers", async () => {
    const api = createHttpServer((_request, response) => {
      response.writeHead(200);
      response.flushHeaders();
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const startedAt = Date.now();
    const body = await fetch(`http://127.0.0.1:${webPort}/api/candles`, {
      signal: AbortSignal.timeout(8_000),
    }).then((response) => response.text());

    expect(body).toBe("");
    expect(Date.now() - startedAt).toBeLessThan(7_000);
  }, 9_000);
});

describe("synthetic-only authorization proxy", () => {
  it("does not forward browser Bearer tokens to a different API origin in the synthetic process", () => {
    vi.stubEnv("SYNTHETIC_ISSUER_ORIGIN", "https://synthetic-issuer:8443");
    expect(() =>
      createWebServer(
        "https://foreign.invalid",
        "https://synthetic-issuer:8443",
      ),
    ).toThrow("Synthetic API origin is not private");
  });

  it("refuses to start synthetic authorization in a deployed process", () => {
    vi.stubEnv("LAB_DEPLOYED", "1");
    expect(() =>
      createWebServer("http://127.0.0.1:1", "https://synthetic-issuer:8443"),
    ).toThrow("Synthetic authorization is unavailable in deployment");
  });

  it("forwards only the two approved code endpoints without browser credentials", async () => {
    const received = [];
    const issuer = createHttpServer(async (request, response) => {
      let body = "";
      for await (const chunk of request) body += chunk;
      received.push({
        method: request.method,
        url: request.url,
        body,
        authorization: request.headers.authorization,
        cookie: request.headers.cookie,
        contentLength: request.headers["content-length"],
      });
      response.writeHead(200, {
        "Content-Type": "application/json",
        "Set-Cookie": "session=not-allowed; HttpOnly",
      });
      response.end("{}");
    });
    const issuerPort = await listen(issuer);
    const webPort = await listen(
      createWebServer("http://127.0.0.1:1", `http://127.0.0.1:${issuerPort}`),
    );
    const origin = `http://127.0.0.1:${webPort}`;
    const query = "?response_type=code&client_id=synthetic-research-web";

    expect(
      (
        await fetch(`${origin}/auth/authorize${query}`, {
          headers: { Cookie: "session=ignored" },
        })
      ).status,
    ).toBe(200);
    const exchanged = await fetch(`${origin}/auth/token`, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
        Authorization: "Bearer do-not-forward",
        Cookie: "session=ignored",
        Origin: origin,
      },
      body: "grant_type=authorization_code",
    });
    expect(exchanged.status).toBe(200);
    expect(exchanged.headers.get("set-cookie")).toBeNull();
    for (const path of ["/token", "/jwks", "/auth/unknown"]) {
      expect((await fetch(`${origin}${path}`)).status).toBe(404);
    }
    expect(received).toEqual([
      {
        method: "GET",
        url: `/auth/authorize${query}`,
        body: "",
        authorization: undefined,
        cookie: undefined,
        contentLength: undefined,
      },
      {
        method: "POST",
        url: "/auth/token",
        body: "grant_type=authorization_code",
        authorization: undefined,
        cookie: undefined,
        contentLength: String(
          Buffer.byteLength("grant_type=authorization_code"),
        ),
      },
    ]);
  });

  it("denies foreign origins and disables synthetic routes in deployed mode", async () => {
    const issuer = createHttpServer((request, response) => {
      request.resume();
      response.end("{}");
    });
    const issuerPort = await listen(issuer);
    const webPort = await listen(
      createWebServer("http://127.0.0.1:1", `http://127.0.0.1:${issuerPort}`),
    );
    expect(
      (
        await fetch(`http://127.0.0.1:${webPort}/auth/authorize`, {
          headers: { Origin: "https://foreign.invalid" },
        })
      ).status,
    ).toBe(403);
    expect((await fetch(`http://127.0.0.1:${webPort}/auth/token`)).status).toBe(
      405,
    );
    expect(
      (
        await fetch(`http://127.0.0.1:${webPort}/auth/token`, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: "grant_type=authorization_code",
        })
      ).status,
    ).toBe(403);
  });
});

describe("same-origin WebSocket routing", () => {
  it("never forwards browser credentials on an upgrade", async () => {
    const observed = [];
    const api = createHttpServer();
    api.on("upgrade", (request, socket) => {
      observed.push({
        authorization: request.headers.authorization,
        cookie: request.headers.cookie,
      });
      socket.end("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n");
    });
    const apiPort = await listen(api);
    const webPort = await listen(
      createWebServer(`http://127.0.0.1:${apiPort}`),
    );
    const socket = connect(webPort, "127.0.0.1");
    await new Promise((resolve) => socket.once("connect", resolve));
    socket.once("data", () => socket.destroy());
    socket.write(
      `GET /ws HTTP/1.1\r\nHost: 127.0.0.1:${webPort}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nAuthorization: Bearer synthetic-access\r\nCookie: session=ignored\r\nSec-WebSocket-Key: ${Buffer.from("test-key").toString("base64")}\r\nSec-WebSocket-Version: 13\r\n\r\n`,
    );
    await new Promise((resolve) => socket.once("close", resolve));
    expect(observed).toEqual([{ authorization: undefined, cookie: undefined }]);
  });

  it("forwards /ws frames to the private API and rejects other upgrades", async () => {
    const api = createHttpServer();
    api.on("upgrade", (request, socket) => {
      expect(request.url).toBe("/ws");
      const accept = createHash("sha1")
        .update(
          `${request.headers["sec-websocket-key"]}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`,
        )
        .digest("base64");
      socket.write(
        `HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`,
      );
      const message = Buffer.from("upstream-candle");
      socket.write(
        Buffer.concat([Buffer.from([0x81, message.length]), message]),
      );
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const socket = new WebSocket(`ws://127.0.0.1:${webPort}/ws`);
    const message = new Promise((resolve, reject) => {
      socket.addEventListener("message", (event) => resolve(event.data), {
        once: true,
      });
      socket.addEventListener("error", reject, { once: true });
    });
    await expect(message).resolves.toBe("upstream-candle");
    socket.close();
    const rejected = new WebSocket(`ws://127.0.0.1:${webPort}/not-ws`);
    await expect(
      new Promise((resolve, reject) => {
        rejected.addEventListener("open", resolve, { once: true });
        rejected.addEventListener("error", reject, { once: true });
      }),
    ).rejects.toBeTruthy();
  });

  it("rejects malformed WebSocket upgrade URLs", async () => {
    const api = createHttpServer();
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const response = await new Promise((resolve, reject) => {
      const socket = connect(webPort, "127.0.0.1", () => {
        socket.write(
          "GET http://[ HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n",
        );
      });
      let result = "";
      socket.setEncoding("utf8");
      socket.on("data", (chunk) => (result += chunk));
      socket.on("end", () => resolve(result));
      socket.on("error", reject);
    });

    expect(response).toContain("400 Bad Request");
  });

  it("closes the downstream socket when the upgraded API socket closes", async () => {
    const api = createHttpServer();
    api.on("upgrade", (request, socket) => {
      const accept = createHash("sha1")
        .update(
          `${request.headers["sec-websocket-key"]}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`,
        )
        .digest("base64");
      socket.end(
        `HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`,
      );
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const downstream = connect(webPort, "127.0.0.1");
    let response = "";
    const handshake = new Promise((resolve) => {
      downstream.on("data", (chunk) => {
        response += chunk.toString();
        if (response.includes("\r\n\r\n")) resolve(response);
      });
    });
    const closed = new Promise((resolve) => downstream.once("close", resolve));
    downstream.write(
      `GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${Buffer.from("test-key").toString("base64")}\r\nSec-WebSocket-Version: 13\r\n\r\n`,
    );

    await expect(handshake).resolves.toContain("101 Switching Protocols");
    await expect(
      Promise.race([
        closed.then(() => true),
        new Promise((resolve) => setTimeout(() => resolve(false), 500)),
      ]),
    ).resolves.toBe(true);
  });

  it("closes the proxy sockets when the downstream socket closes", async () => {
    const api = createHttpServer();
    let resolveUpstreamEnded;
    const upstreamEnded = new Promise((resolve) => {
      resolveUpstreamEnded = resolve;
    });
    api.on("upgrade", (request, socket) => {
      socket.once("end", resolveUpstreamEnded);
      const accept = createHash("sha1")
        .update(
          `${request.headers["sec-websocket-key"]}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`,
        )
        .digest("base64");
      socket.write(
        `HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`,
      );
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    let proxySocket;
    let resolveProxySocketClosed;
    const proxySocketClosed = new Promise((resolve) => {
      resolveProxySocketClosed = resolve;
    });
    web.on("upgrade", (_request, socket) => {
      proxySocket = socket;
      socket.once("close", resolveProxySocketClosed);
    });
    const webPort = await listen(web);

    const downstream = connect(webPort, "127.0.0.1");
    let response = "";
    const handshake = new Promise((resolve) => {
      downstream.on("data", (chunk) => {
        response += chunk.toString();
        if (response.includes("\r\n\r\n")) resolve(response);
      });
    });
    downstream.write(
      `GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${Buffer.from("test-key").toString("base64")}\r\nSec-WebSocket-Version: 13\r\n\r\n`,
    );
    await expect(handshake).resolves.toContain("101 Switching Protocols");
    downstream.end();

    await Promise.all([proxySocketClosed, upstreamEnded]);
    expect(proxySocket.destroyed).toBe(true);
  });

  it("closes the downstream socket when the upgraded API socket errors", async () => {
    const api = createHttpServer();
    api.on("upgrade", (request, socket) => {
      socket.on("error", () => {});
      const accept = createHash("sha1")
        .update(
          `${request.headers["sec-websocket-key"]}258EAFA5-E914-47DA-95CA-C5AB0DC85B11`,
        )
        .digest("base64");
      socket.write(
        `HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`,
        () => socket.destroy(new Error("upstream reset")),
      );
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const downstream = connect(webPort, "127.0.0.1");
    downstream.on("error", () => {});
    let response = "";
    const handshake = new Promise((resolve) => {
      downstream.on("data", (chunk) => {
        response += chunk.toString();
        if (response.includes("\r\n\r\n")) resolve(response);
      });
    });
    const closed = new Promise((resolve) => downstream.once("close", resolve));
    downstream.write(
      `GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${Buffer.from("test-key").toString("base64")}\r\nSec-WebSocket-Version: 13\r\n\r\n`,
    );

    await expect(handshake).resolves.toContain("101 Switching Protocols");
    await expect(closed).resolves.toBeDefined();
  });

  it("returns a bounded error when the WebSocket API never handshakes", async () => {
    const api = createHttpServer(() => {});
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const startedAt = Date.now();
    const response = await new Promise((resolve, reject) => {
      const downstream = connect(webPort, "127.0.0.1", () => {
        downstream.write(
          `GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: ${Buffer.from("test-key").toString("base64")}\r\nSec-WebSocket-Version: 13\r\n\r\n`,
        );
      });
      let result = "";
      downstream.setEncoding("utf8");
      downstream.on("data", (chunk) => (result += chunk));
      downstream.on("end", () => resolve(result));
      downstream.on("error", reject);
    });

    expect(response).toContain("504 Gateway Timeout");
    expect(Date.now() - startedAt).toBeLessThan(7_000);
  }, 9_000);
});
