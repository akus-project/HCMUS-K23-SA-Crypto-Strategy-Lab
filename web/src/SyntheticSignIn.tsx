import { useEffect, useRef, useState } from "react";

import { beginSyntheticSignIn, completeSyntheticSignIn } from "./syntheticAuth";

type SignInState = "ready" | "redirecting" | "expired" | "unavailable";

export function SyntheticSignIn({
  onAuthenticated,
  expired = false,
}: {
  onAuthenticated: () => void;
  expired?: boolean;
}) {
  const [state, setState] = useState<SignInState>(
    expired ? "expired" : "ready",
  );
  const callbackStarted = useRef(false);

  useEffect(() => {
    if (
      window.location.pathname !== "/auth/callback" ||
      callbackStarted.current
    )
      return;
    callbackStarted.current = true;
    const callback = new URL(window.location.href);
    window.history.replaceState(null, "", "/");
    void completeSyntheticSignIn(callback)
      .then(onAuthenticated)
      .catch(() => setState("unavailable"));
  }, [onAuthenticated]);

  async function signIn() {
    setState("redirecting");
    try {
      window.location.assign(await beginSyntheticSignIn());
    } catch {
      setState("unavailable");
    }
  }

  const content = {
    ready: {
      title: "Continue to your research",
      detail:
        "Sign in with the local synthetic identity provider to access your research. Your existing local demo is separate.",
      button: "Continue with identity provider",
      label: "Research workspace",
    },
    redirecting: {
      title: "Opening secure sign-in",
      detail:
        "Preparing an authorization-code request with PKCE. No password is handled here.",
      button: "Opening sign-in…",
      label: "Please wait",
    },
    expired: {
      title: "Sign in again to continue",
      detail:
        "Your research session has expired. Private data and actions remain unavailable until a new session is validated.",
      button: "Sign in again",
      label: "Session ended",
    },
    unavailable: {
      title: "We couldn't verify your session",
      detail:
        "Access is paused while verification is unavailable. No private result was opened or run accepted.",
      button: "Try signing in again",
      label: "Verification unavailable",
    },
  }[state];

  return (
    <main className="research-sign-in">
      <div className="research-sign-in__heading">
        <span className="research-sign-in__eyebrow">
          CRYPTO STRATEGY LAB / RESEARCH ACCESS
        </span>
        <h1>{content.title}</h1>
        <p>{content.detail}</p>
      </div>
      <section className="research-sign-in__panel" aria-label={content.label}>
        <strong>{content.label}</strong>
        <p>You&apos;ll leave the lab briefly to sign in, then return here.</p>
        <button
          type="button"
          disabled={state === "redirecting"}
          onClick={() => void signIn()}
        >
          {content.button} <span aria-hidden="true">→</span>
        </button>
        <small>
          No anonymous or trusted-demo fallback. No credentials are requested
          here.
        </small>
      </section>
    </main>
  );
}
