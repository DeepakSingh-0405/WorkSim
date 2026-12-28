"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { checkBackendHealth } from "../lib/api";

export function BackendStatus() {
  const [state, setState] = useState({ status: "loading", detail: "", error: "" });
  const abortRef = useRef(null);

  const runCheck = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setState({ status: "loading", detail: "", error: "" });
    try {
      const data = await checkBackendHealth({ signal: controller.signal });
      if (data?.status !== "ok") {
        setState({
          status: "error",
          detail: "",
          error: "Backend health check returned an unexpected status.",
        });
        return;
      }
      setState({
        status: "ok",
        detail: `${data.service || "backend"} (${data.environment || "unknown"})`,
        error: "",
      });
    } catch (err) {
      if (err?.name === "AbortError") return;
      setState({
        status: "error",
        detail: "",
        error: err?.message || "Backend service is unavailable.",
      });
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial mount health probe manages its own AbortController
    runCheck();
    return () => abortRef.current?.abort();
  }, [runCheck]);

  return (
    <section
      aria-labelledby="backend-status-heading"
      className="rounded border border-[var(--surface-border)] bg-black p-4 text-xs"
    >
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className={`h-2 w-2 rounded-full ${
              state.status === "ok"
                ? "bg-emerald-400"
                : state.status === "error"
                  ? "bg-red-400"
                  : "bg-white/40"
            }`}
          />
          <h2 id="backend-status-heading" className="font-mono uppercase tracking-wider text-white">
            Simulation Engine Status
          </h2>
        </div>
        <button
          type="button"
          onClick={runCheck}
          disabled={state.status === "loading"}
          className="min-h-8 rounded border border-[var(--surface-border)] px-3 py-1 text-xs font-medium text-white hover:border-[var(--surface-border-strong)] disabled:opacity-50"
        >
          {state.status === "loading" ? "Checking..." : "Recheck"}
        </button>
      </div>

      {state.status === "loading" && (
        <p className="mt-2 font-mono text-[var(--text-muted)]">Probing simulation API...</p>
      )}

      {state.status === "ok" && (
        <p role="status" className="mt-2 font-mono text-emerald-400">
          Connected · {state.detail}
        </p>
      )}

      {state.status === "error" && (
        <p role="alert" className="mt-2 font-mono text-red-400">
          Unavailable · {state.error}
        </p>
      )}
    </section>
  );
}
