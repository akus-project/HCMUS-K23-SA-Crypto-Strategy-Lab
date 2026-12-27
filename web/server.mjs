import { createServer, request as requestHttp } from "node:http";
import { request as requestHttps } from "node:https";
import { readFile } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = resolve(fileURLToPath(new URL("./dist", import.meta.url)));
const UPSTREAM_TIMEOUT_MS = 5_000;
const contentTypes = new Map([
  [".css", "text/css; charset=utf-8"],
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".svg", "image/svg+xml"],
]);

export function createWebServer(
  apiOrigin = process.env.API_ORIGIN ?? "http://api:8000",
) {
  const api = new URL(apiOrigin);
  const proxyRequest = api.protocol === "https:" ? requestHttps : requestHttp;

  const server = createServer(async (request, response) => {
    let incomingUrl;
    try {
      incomingUrl = new URL(request.url ?? "/", "http://localhost");
    } catch {
      response.writeHead(400).end();
      return;
    }
    const pathname = incomingUrl.pathname;

    const traceRequest = /^\/api\/experiments\/[A-Za-z0-9-]+\/trace$/.test(
      pathname,
    );
    const traceRead =
      /^\/api\/experiments\/[A-Za-z0-9-]+\/trace(?:\/pages\/\d+)?$/.test(
        pathname,
      );
    const researchCollection =
      pathname === "/api/strategy-definitions" ||
      pathname === "/api/experiments";
    const searchStart = pathname === "/api/search-runs";
    const searchRun =
      /^\/api\/search-runs\/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/.test(
        pathname,
      );
    const searchControl =
      /^\/api\/search-runs\/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\/(?:pause|resume)$/.test(
        pathname,
      );
    const allowedApiRoute =
      pathname === "/api/strategies" ||
      researchCollection ||
      searchStart ||
      searchRun ||
      searchControl ||
      pathname === "/api/candles" ||
      pathname === "/api/leaderboard" ||
      pathname === "/api/news" ||
      pathname === "/api/sentiment" ||
      pathname === "/api/sentiment/distribution" ||
      /^\/api\/experiments\/[A-Za-z0-9-]+(?:\/trades)?$/.test(pathname) ||
      traceRead;
    if (pathname.startsWith("/api/") && allowedApiRoute) {
      const allowedMethods =
        searchStart || searchControl
          ? ["POST"]
          : traceRequest || researchCollection
            ? ["GET", "POST"]
            : ["GET"];
      if (!allowedMethods.includes(request.method)) {
        response.writeHead(405, { Allow: allowedMethods.join(", ") }).end();
        return;
      }
      const upstream = proxyRequest(
        new URL(`${incomingUrl.pathname}${incomingUrl.search}`, api),
        {
          method: request.method,
          headers: {
            accept: request.headers.accept ?? "*/*",
            ...(request.headers["content-type"] && {
              "content-type": request.headers["content-type"],
            }),
          },
        },
        (upstreamResponse) => {
          response.writeHead(
            upstreamResponse.statusCode ?? 502,
            upstreamResponse.headers,
          );
          upstreamResponse.on("end", () => clearTimeout(timeout));
          upstreamResponse.on("error", () => {
            clearTimeout(timeout);
            response.destroy();
          });
          upstreamResponse.pipe(response);
        },
      );
      const timeout = setTimeout(() => {
        const error = new Error("API request timed out");
        error.code = "ETIMEDOUT";
        upstream.destroy(error);
      }, UPSTREAM_TIMEOUT_MS);
      timeout.unref();
      upstream.on("error", (error) => {
        clearTimeout(timeout);
        if (response.destroyed || response.writableEnded) return;
        if (!response.headersSent) {
          response.writeHead(error.code === "ETIMEDOUT" ? 504 : 502);
        }
        response.end();
      });
      request.on("aborted", () => upstream.destroy());
      response.on("close", () => {
        if (!response.writableEnded) upstream.destroy();
      });
      request.pipe(upstream);
      return;
    }

    if (pathname.startsWith("/api/")) {
      response.writeHead(request.method === "GET" ? 404 : 405).end();
      return;
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.writeHead(405, { Allow: "GET, HEAD" }).end();
      return;
    }

    let decodedPath;
    try {
      decodedPath = decodeURIComponent(pathname);
    } catch {
      response.writeHead(400).end();
      return;
    }
    const requestedPath = decodedPath === "/" ? "/index.html" : decodedPath;
    const filePath = resolve(root, `.${requestedPath}`);
    if (
      !filePath.startsWith(`${root}${sep}`) &&
      filePath !== resolve(root, "index.html")
    ) {
      response.writeHead(404).end();
      return;
    }

    try {
      const content = await readFile(filePath);
      response.writeHead(200, {
        "Content-Type":
          contentTypes.get(extname(filePath)) ?? "application/octet-stream",
        "X-Content-Type-Options": "nosniff",
      });
      response.end(request.method === "HEAD" ? undefined : content);
    } catch {
      response.writeHead(404).end();
    }
  });

  server.on("upgrade", (request, socket, head) => {
    let pathname;
    try {
      pathname = new URL(request.url ?? "/", "http://localhost").pathname;
    } catch {
      socket.end("HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n");
      return;
    }
    if (pathname !== "/ws") {
      socket.end("HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n");
      return;
    }
    let upgraded = false;
    let upstreamSocket;
    const upstream = proxyRequest(new URL("/ws", api), {
      method: "GET",
      headers: {
        ...request.headers,
        host: api.host,
      },
    });
    const timeout = setTimeout(() => {
      const error = new Error("WebSocket handshake timed out");
      error.code = "ETIMEDOUT";
      upstream.destroy(error);
    }, UPSTREAM_TIMEOUT_MS);
    timeout.unref();
    const closeSockets = () => {
      clearTimeout(timeout);
      upstream.destroy();
      upstreamSocket?.destroy();
      if (!socket.destroyed) socket.destroy();
    };
    socket.on("error", closeSockets);
    socket.on("close", closeSockets);
    socket.on("end", closeSockets);
    upstream.on("upgrade", (response, connectedSocket, upstreamHead) => {
      upgraded = true;
      clearTimeout(timeout);
      upstreamSocket = connectedSocket;
      connectedSocket.on("error", closeSockets);
      connectedSocket.on("close", closeSockets);
      connectedSocket.on("end", closeSockets);
      connectedSocket.on("finish", closeSockets);
      socket.on("finish", closeSockets);
      const status = `HTTP/1.1 ${response.statusCode} ${response.statusMessage}\r\n`;
      const headers = Object.entries(response.headers)
        .flatMap(([name, value]) =>
          (Array.isArray(value) ? value : [value]).map(
            (entry) => `${name}: ${entry}\r\n`,
          ),
        )
        .join("");
      if (socket.destroyed) {
        connectedSocket.destroy();
        return;
      }
      socket.write(`${status}${headers}\r\n`);
      if (upstreamHead.length) socket.write(upstreamHead);
      if (head.length) connectedSocket.write(head);
      socket.pipe(connectedSocket).pipe(socket);
    });
    upstream.on("response", (response) => {
      clearTimeout(timeout);
      socket.end(
        `HTTP/1.1 ${response.statusCode} ${response.statusMessage}\r\nConnection: close\r\n\r\n`,
      );
    });
    upstream.on("error", (error) => {
      clearTimeout(timeout);
      if (upgraded) {
        upstreamSocket?.destroy();
        socket.destroy();
        return;
      }
      if (socket.destroyed) return;
      const status =
        error.code === "ETIMEDOUT" ? "504 Gateway Timeout" : "502 Bad Gateway";
      socket.end(`HTTP/1.1 ${status}\r\nConnection: close\r\n\r\n`);
    });
    upstream.end();
  });

  return server;
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  createWebServer().listen(Number(process.env.PORT ?? "4173"), "0.0.0.0");
}
