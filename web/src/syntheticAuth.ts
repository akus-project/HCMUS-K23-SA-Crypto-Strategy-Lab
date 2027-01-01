const CLIENT_ID = "synthetic-research-web";
const CALLBACK = "http://127.0.0.1:4173/auth/callback";
const PENDING = "synthetic-research-pkce";

let session: { token: string; expiresAt: number } | null = null;

function randomValue(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join(
    "",
  );
}

export async function beginSyntheticSignIn(): Promise<string> {
  session = null;
  const state = randomValue();
  const verifier = randomValue();
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(verifier),
  );
  const challenge = btoa(String.fromCharCode(...new Uint8Array(digest)))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
  sessionStorage.setItem(PENDING, JSON.stringify({ state, verifier }));
  const url = new URL("/auth/authorize", CALLBACK);
  url.search = new URLSearchParams({
    client_id: CLIENT_ID,
    redirect_uri: CALLBACK,
    response_type: "code",
    scope: "research:access",
    code_challenge: challenge,
    code_challenge_method: "S256",
    state,
  }).toString();
  return url.toString();
}

export async function completeSyntheticSignIn(
  callback: URL,
  fetcher: typeof fetch = fetch,
): Promise<void> {
  const pending = sessionStorage.getItem(PENDING);
  sessionStorage.removeItem(PENDING);
  session = null;
  const code = callback.searchParams.getAll("code");
  const state = callback.searchParams.getAll("state");
  let saved: unknown;
  try {
    saved = pending && JSON.parse(pending);
  } catch {
    throw new Error("Research sign-in could not be verified");
  }
  if (
    !saved ||
    typeof saved !== "object" ||
    !("state" in saved) ||
    !("verifier" in saved) ||
    typeof saved.state !== "string" ||
    typeof saved.verifier !== "string" ||
    callback.origin !== new URL(CALLBACK).origin ||
    callback.pathname !== "/auth/callback" ||
    code.length !== 1 ||
    !code[0] ||
    state.length !== 1 ||
    state[0] !== saved.state
  ) {
    throw new Error("Research sign-in could not be verified");
  }
  const response = await fetcher("/auth/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: CLIENT_ID,
      redirect_uri: CALLBACK,
      code: code[0],
      code_verifier: saved.verifier,
    }),
    credentials: "omit",
  });
  if (!response.ok) throw new Error("Research sign-in could not be verified");
  const body: unknown = await response.json();
  if (
    !body ||
    typeof body !== "object" ||
    !("access_token" in body) ||
    !("token_type" in body) ||
    !("expires_in" in body) ||
    typeof body.access_token !== "string" ||
    !body.access_token ||
    body.token_type !== "Bearer" ||
    typeof body.expires_in !== "number" ||
    !Number.isFinite(body.expires_in) ||
    body.expires_in <= 0 ||
    body.expires_in > 900
  ) {
    throw new Error("Research sign-in could not be verified");
  }
  session = {
    token: body.access_token,
    expiresAt: Date.now() + body.expires_in * 1000,
  };
}

export function clearSyntheticSession(): void {
  session = null;
  sessionStorage.removeItem(PENDING);
}

export function syntheticAccessToken(): string | null {
  if (!session || Date.now() >= session.expiresAt) {
    session = null;
    return null;
  }
  return session.token;
}

export async function syntheticFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
  fetcher: typeof fetch = fetch,
): Promise<Response> {
  const token = syntheticAccessToken();
  if (!token) throw new Error("Research session expired");
  const url = new URL(
    typeof input === "string"
      ? input
      : input instanceof URL
        ? input.href
        : input.url,
    CALLBACK,
  );
  if (
    url.origin !== new URL(CALLBACK).origin ||
    !url.pathname.startsWith("/api/")
  ) {
    throw new Error("Research request origin is not allowed");
  }
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const response = await fetcher(input, {
    ...init,
    headers,
    credentials: "omit",
  });
  if (response.status === 401) {
    clearSyntheticSession();
    throw new Error("Research session expired");
  }
  return response;
}

export function researchFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  return import.meta.env.VITE_SYNTHETIC_AUTH === "true" &&
    import.meta.env.MODE !== "test"
    ? syntheticFetch(input, init)
    : fetch(input, init);
}
