// @vitest-environment node

import {
  createServer as createHttpServer,
  request as requestHttp,
} from "node:http";
import { createHash } from "node:crypto";
import { connect } from "node:net";

import { afterEach, describe, expect, it } from "vitest";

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
});

describe("same-origin API routing", () => {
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

  it("does not proxy unrelated API routes or write methods", async () => {
    const api = createHttpServer((_request, response) => {
      response.writeHead(200).end("upstream reached");
    });
    const apiPort = await listen(api);
    const web = createWebServer(`http://127.0.0.1:${apiPort}`);
    const webPort = await listen(web);

    const unrelated = await fetch(
      `http://127.0.0.1:${webPort}/api/leaderboard`,
    );
    const wrongMethod = await fetch(`http://127.0.0.1:${webPort}/api/candles`, {
      method: "POST",
    });

    expect(unrelated.status).toBe(404);
    expect(wrongMethod.status).toBe(405);
  });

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
});

describe("same-origin WebSocket routing", () => {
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
});
