import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SyntheticSignIn } from "./SyntheticSignIn";
import { clearSyntheticSession } from "./syntheticAuth";

afterEach(() => {
  clearSyntheticSession();
  sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("synthetic sign-in states", () => {
  it("offers research entry with no anonymous workspace or password form", () => {
    render(<SyntheticSignIn onAuthenticated={() => {}} />);
    expect(
      screen.getByRole("heading", { name: "Continue to your research" }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Continue with identity provider" }),
    ).toBeEnabled();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("shows verification unavailable for a callback without matching pending state", async () => {
    history.replaceState(null, "", "/auth/callback?code=wrong&state=wrong");
    render(<SyntheticSignIn onAuthenticated={() => {}} />);
    expect(
      await screen.findByRole("heading", {
        name: "We couldn't verify your session",
      }),
    ).toBeVisible();
    expect(location.search).toBe("");
    history.replaceState(null, "", "/");
  });

  it("keeps a retry action when the session expires", () => {
    render(<SyntheticSignIn onAuthenticated={() => {}} expired />);
    expect(
      screen.getByRole("heading", { name: "Sign in again to continue" }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Sign in again" })).toBeEnabled();
  });
});
