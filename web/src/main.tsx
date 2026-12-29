import React from "react";
import ReactDOM from "react-dom/client";
import { useCallback, useEffect, useState } from "react";

import { App } from "./App";
import { SyntheticSignIn } from "./SyntheticSignIn";
import { clearSyntheticSession, syntheticAccessToken } from "./syntheticAuth";
import "./style.css";

function SyntheticWorkspace() {
  const [authenticated, setAuthenticated] = useState(false);
  const [expired, setExpired] = useState(false);
  const signedIn = useCallback(() => {
    setAuthenticated(true);
    setExpired(false);
  }, []);
  useEffect(() => {
    if (!authenticated) return;
    const check = () => {
      if (syntheticAccessToken()) return;
      clearSyntheticSession();
      setAuthenticated(false);
      setExpired(true);
    };
    const interval = window.setInterval(check, 1_000);
    window.addEventListener("focus", check);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("focus", check);
    };
  }, [authenticated]);
  return authenticated ? (
    <>
      <button
        className="research-logout"
        type="button"
        onClick={() => {
          clearSyntheticSession();
          setAuthenticated(false);
          setExpired(false);
        }}
      >
        Sign out of research
      </button>
      <App />
    </>
  ) : (
    <SyntheticSignIn onAuthenticated={signedIn} expired={expired} />
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {import.meta.env.VITE_SYNTHETIC_AUTH === "true" ? (
      <SyntheticWorkspace />
    ) : (
      <App />
    )}
  </React.StrictMode>,
);
