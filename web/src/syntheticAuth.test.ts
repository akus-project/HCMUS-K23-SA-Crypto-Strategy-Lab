import { afterEach, describe, expect, it, vi } from "vitest";

import {
  beginSyntheticSignIn,
  completeSyntheticSignIn,
  clearSyntheticSession,
  syntheticAccessToken,
  syntheticFetch,
  researchFetch,
} from "./syntheticAuth";

afterEach(() => {
  clearSyntheticSession();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("synthetic-only browser session", () => {
  it("creates PKCE S256 with one pending redirect state and no token in storage", async () => {
    const url = new URL(await beginSyntheticSignIn());
    expect(url.pathname).toBe("/auth/authorize");
    expect(url.searchParams.get("client_id")).toBe("synthetic-research-web");
    expect(url.searchParams.get("redirect_uri")).toBe(
      "http://127.0.0.1:4173/auth/callback",
    );
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("code_challenge")?.length).toBe(43);
    expect(url.searchParams.get("state")?.length).toBeGreaterThanOrEqual(32);
    expect(JSON.stringify(sessionStorage)).not.toContain("access_token");
  });

  it("exchanges only matching callback state, then keeps access token in memory", async () => {
    const url = new URL(await beginSyntheticSignIn());
    const state = url.searchParams.get("state");
    const fetcher = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "synthetic-token",
          token_type: "Bearer",
          expires_in: 300,
        }),
        { status: 200 },
      ),
    );
    await completeSyntheticSignIn(
      new URL(`http://127.0.0.1:4173/auth/callback?code=one&state=${state}`),
      fetcher,
    );
    expect(syntheticAccessToken()).toBe("synthetic-token");
    expect(fetcher).toHaveBeenCalledOnce();
    expect(JSON.stringify(sessionStorage)).not.toContain("synthetic-token");
    expect(localStorage.length).toBe(0);
  });

  it("rejects foreign origin or wrong state before exchange and clears pending data", async () => {
    const fetcher = vi.fn();
    await beginSyntheticSignIn();
    await expect(
      completeSyntheticSignIn(
        new URL("https://foreign.invalid/auth/callback?code=one&state=wrong"),
        fetcher,
      ),
    ).rejects.toThrow();
    expect(fetcher).not.toHaveBeenCalled();
    expect(sessionStorage.length).toBe(0);
    expect(syntheticAccessToken()).toBeNull();
  });

  it("denies protected fetch after expiry, on reload or logout without fallback", async () => {
    const url = new URL(await beginSyntheticSignIn());
    const fetcher = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "synthetic-token",
          token_type: "Bearer",
          expires_in: 1,
        }),
        { status: 200 },
      ),
    );
    await completeSyntheticSignIn(
      new URL(
        `http://127.0.0.1:4173/auth/callback?code=one&state=${url.searchParams.get("state")}`,
      ),
      fetcher,
    );
    vi.spyOn(Date, "now").mockReturnValue(Date.now() + 2_000);
    await expect(
      syntheticFetch("/api/experiments", {}, fetcher),
    ).rejects.toThrow("Research session expired");
    expect(fetcher).toHaveBeenCalledOnce();
    clearSyntheticSession();
    expect(syntheticAccessToken()).toBeNull();
  });

  it("adds Bearer only for same-origin REST without cookies or foreign requests", async () => {
    const url = new URL(await beginSyntheticSignIn());
    const exchange = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "synthetic-token",
          token_type: "Bearer",
          expires_in: 300,
        }),
        { status: 200 },
      ),
    );
    await completeSyntheticSignIn(
      new URL(
        `http://127.0.0.1:4173/auth/callback?code=one&state=${url.searchParams.get("state")}`,
      ),
      exchange,
    );
    const upstream = vi.fn().mockResolvedValue(new Response("{}"));
    await syntheticFetch("/api/experiments", { method: "GET" }, upstream);
    const forwarded = upstream.mock.calls[0][1] as RequestInit;
    expect(new Headers(forwarded.headers).get("Authorization")).toBe(
      "Bearer synthetic-token",
    );
    expect(forwarded.credentials).toBe("omit");
    await expect(
      syntheticFetch("https://foreign.invalid/api/experiments", {}, upstream),
    ).rejects.toThrow("origin");
    expect(upstream).toHaveBeenCalledOnce();
  });

  it("drops an invalidated session after a protected API denial", async () => {
    const url = new URL(await beginSyntheticSignIn());
    await completeSyntheticSignIn(
      new URL(
        `http://127.0.0.1:4173/auth/callback?code=one&state=${url.searchParams.get("state")}`,
      ),
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            access_token: "synthetic-token",
            token_type: "Bearer",
            expires_in: 300,
          }),
          { status: 200 },
        ),
      ),
    );
    const upstream = vi
      .fn()
      .mockResolvedValue(new Response("{}", { status: 401 }));
    await expect(
      syntheticFetch("/api/experiments", {}, upstream),
    ).rejects.toThrow("Research session expired");
    expect(syntheticAccessToken()).toBeNull();
  });

  it("clears a still-valid token immediately on sign-out", async () => {
    const url = new URL(await beginSyntheticSignIn());
    await completeSyntheticSignIn(
      new URL(
        `http://127.0.0.1:4173/auth/callback?code=one&state=${url.searchParams.get("state")}`,
      ),
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            access_token: "synthetic-token",
            token_type: "Bearer",
            expires_in: 300,
          }),
          { status: 200 },
        ),
      ),
    );
    expect(syntheticAccessToken()).toBe("synthetic-token");
    clearSyntheticSession();
    expect(syntheticAccessToken()).toBeNull();
    expect(sessionStorage.length).toBe(0);
    const upstream = vi.fn();
    await expect(
      syntheticFetch("/api/experiments", {}, upstream),
    ).rejects.toThrow("Research session expired");
    expect(upstream).not.toHaveBeenCalled();
  });

  it("retains the existing demo fetch path when synthetic auth is disabled", async () => {
    const original = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response("{}"));
    await researchFetch("/api/candles");
    expect(original).toHaveBeenCalledWith("/api/candles", undefined);
  });
});
