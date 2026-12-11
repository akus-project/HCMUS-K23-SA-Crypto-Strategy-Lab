import { createServer, request as requestHttp } from "node:http";
import { request as requestHttps } from "node:https";
import { readFile } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = resolve(fileURLToPath(new URL("./dist", import.meta.url)));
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

    if (pathname === "/api/candles") {
      if (request.method !== "GET") {
        response.writeHead(405, { Allow: "GET" }).end();
        return;
      }
      const upstream = proxyRequest(
        new URL(`${incomingUrl.pathname}${incomingUrl.search}`, api),
        { method: "GET", headers: { accept: request.headers.accept ?? "*/*" } },
        (upstreamResponse) => {
          response.writeHead(
            upstreamResponse.statusCode ?? 502,
            upstreamResponse.headers,
          );
          upstreamResponse.pipe(response);
        },
      );
      upstream.on("error", () => {
        if (!response.headersSent) response.writeHead(502);
        response.end();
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
    const upstream = proxyRequest(new URL("/ws", api), {
      method: "GET",
      headers: {
        ...request.headers,
        host: api.host,
      },
    });
    upstream.on("upgrade", (response, upstreamSocket, upstreamHead) => {
      const status = `HTTP/1.1 ${response.statusCode} ${response.statusMessage}\r\n`;
      const headers = Object.entries(response.headers)
        .flatMap(([name, value]) =>
          (Array.isArray(value) ? value : [value]).map(
            (entry) => `${name}: ${entry}\r\n`,
          ),
        )
        .join("");
      socket.write(`${status}${headers}\r\n`);
      if (upstreamHead.length) socket.write(upstreamHead);
      if (head.length) upstreamSocket.write(head);
      socket.pipe(upstreamSocket).pipe(socket);
    });
    upstream.on("response", (response) => {
      socket.end(
        `HTTP/1.1 ${response.statusCode} ${response.statusMessage}\r\nConnection: close\r\n\r\n`,
      );
    });
    upstream.on("error", () => socket.destroy());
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
