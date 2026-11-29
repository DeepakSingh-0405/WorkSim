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
      className="rounded-lg border border-zinc-200 bg-white p-4 text-sm"
    >
      <div className="flex items-center justify-between gap-4">
        <h2 id="backend-status-heading" className="font-medium text-zinc-900">
          Simulation API Connection
        </h2>
        <button
          type="button"
          onClick={runCheck}
          disabled={state.status === "loading"}
          className="min-h-9 rounded-md border border-zinc-300 px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50 disabled:opacity-50"
        >
          {state.status === "loading" ? "Checking..." : "Recheck"}
        </button>
      </div>

      {state.status === "loading" && (
        <p className="mt-2 text-zinc-600">Checking backend health...</p>
      )}

      {state.status === "ok" && (
        <p role="status" className="mt-2 text-emerald-700">
          Connected: {state.detail}
        </p>
      )}

      {state.status === "error" && (
        <p role="alert" className="mt-2 text-red-700">
          Unavailable: {state.error}
        </p>
      )}
    </section>
  );
}
