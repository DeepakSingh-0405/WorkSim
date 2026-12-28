"use client";

import { useState } from "react";

const DEVOPS_TABS = [
  { id: "grafana", label: "Grafana Dashboard" },
  { id: "topology", label: "Topology Telemetry" },
  { id: "runbooks", label: "Runbooks" },
  { id: "cli", label: "SRE Diagnostic CLI" },
  { id: "logs", label: "Logs & Evidence" },
];

const QUICK_CLI_COMMANDS = [
  "kubectl get pods",
  "kubectl describe pod checkout-api-7d9f",
  "terraform lock-info",
];

export function DevOpsDashboardPanels({
  grafanaMetrics,
  topology,
  runbooks,
  terminalHistory,
  logs,
  events,
  onInspectSurface,
  onRunCommand,
  onInspectLogs,
  isRunningCommand,
  isReadOnly,
}) {
  const [activeTab, setActiveTab] = useState("grafana");
  const [commandInput, setCommandInput] = useState("");

  async function handleCliSubmit(event) {
    event.preventDefault();
    const cmd = commandInput.trim();
    if (!cmd || isRunningCommand || isReadOnly) return;
    setCommandInput("");
    await onRunCommand(cmd);
  }

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div
        role="tablist"
        aria-label="SRE observability, topology, runbooks, and CLI"
        className="flex flex-nowrap overflow-x-auto border-b border-[var(--surface-border)] px-3"
      >
        {DEVOPS_TABS.map((tab) => {
          const selected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`devops-tab-${tab.id}`}
              aria-selected={selected}
              onClick={() => setActiveTab(tab.id)}
              className="relative shrink-0 whitespace-nowrap px-3 py-2 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[selected=true]:border-b-2 aria-[selected=true]:border-[var(--track-accent)] aria-[selected=true]:text-[var(--text-primary)]"
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div role="tabpanel" aria-labelledby={`devops-tab-${activeTab}`} className="p-4 text-xs">
        {activeTab === "grafana" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[var(--text-muted)]">
                Simulated Grafana Golden Signals (read-only snapshot telemetry)
              </span>
              <button
                type="button"
                onClick={() => onInspectSurface("grafana_dashboard", "golden_signals")}
                disabled={isReadOnly}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                Record Grafana Inspection
              </button>
            </div>
            <ul className="grid gap-2.5 md:grid-cols-2">
              {(Array.isArray(grafanaMetrics) ? grafanaMetrics : []).map((metric) => {
                const progressId = `grafana-${metric.id}`;
                return (
                  <li
                    key={metric.id}
                    className="space-y-1.5 rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor={progressId} className="font-mono font-semibold text-[var(--text-primary)]">
                        {metric.panel}
                      </label>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                          metric.severity === "CRITICAL"
                            ? "bg-red-100 text-red-900"
                            : "bg-amber-100 text-amber-900"
                        }`}
                      >
                        {metric.severity}
                      </span>
                    </div>
                    <p className="font-mono text-[11px] text-[var(--text-primary)]">
                      Current: {metric.current} · Baseline: {metric.baseline}
                    </p>
                    <progress
                      id={progressId}
                      max={100}
                      value={Number(metric.pct || 0)}
                      className="h-2 w-full overflow-hidden rounded accent-[var(--track-accent)]"
                    />
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {activeTab === "topology" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-900">
                Simulated Cluster Topology (Isolated — No Production Access)
              </span>
              <button
                type="button"
                onClick={() => onInspectSurface("topology_telemetry", "checkout_cluster")}
                disabled={isReadOnly}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                Record Topology Inspection
              </button>
            </div>
            <ul className="grid gap-2.5 md:grid-cols-2">
              {(Array.isArray(topology) ? topology : []).map((node) => (
                <li
                  key={node.id}
                  className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[var(--text-primary)]">{node.name}</span>
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                        node.status === "HEALTHY"
                          ? "bg-emerald-100 text-emerald-900"
                          : "bg-red-100 text-red-900"
                      }`}
                    >
                      {node.status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">{node.kind}</p>
                  <p className="mt-1 text-[11px] text-[var(--text-primary)]">{node.detail}</p>
                </li>
              ))}
            </ul>
          </div>
        )}

        {activeTab === "runbooks" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[var(--text-muted)]">Verified SRE Standard Operating Procedures</span>
              <button
                type="button"
                onClick={() => onInspectSurface("runbooks", "RB-01_RB-02")}
                disabled={isReadOnly}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                Record Runbook Review
              </button>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {(Array.isArray(runbooks) ? runbooks : []).map((rb) => (
                <article
                  key={rb.id}
                  className="space-y-2 rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3"
                >
                  <h4 className="font-semibold text-[var(--text-primary)]">
                    {rb.id}: {rb.title}
                  </h4>
                  <ol className="list-decimal space-y-1 pl-4 text-[11px] text-[var(--text-primary)]">
                    {(rb.steps || []).map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ol>
                </article>
              ))}
            </div>
          </div>
        )}

        {activeTab === "cli" && (
          <div className="space-y-3">
            <p className="text-[11px] text-[var(--text-muted)]">
              Simulated SRE Diagnostic CLI (sandboxed simulation only — zero connection to real infrastructure).
            </p>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_CLI_COMMANDS.map((cmd) => (
                <button
                  key={cmd}
                  type="button"
                  disabled={isReadOnly || isRunningCommand}
                  onClick={() => onRunCommand(cmd)}
                  className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2 py-1 font-mono text-[11px] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
                >
                  $ {cmd}
                </button>
              ))}
            </div>

            <div className="max-h-48 space-y-2 overflow-y-auto rounded bg-zinc-950 p-3 font-mono text-[11px] text-zinc-100">
              {terminalHistory.length === 0 ? (
                <p className="text-zinc-400">Type `help` or click a diagnostic command above.</p>
              ) : (
                terminalHistory.map((item) => (
                  <div key={item.id} className="space-y-1">
                    <div className="text-emerald-300">$ {item.command}</div>
                    <pre className="whitespace-pre-wrap text-zinc-200">{item.output}</pre>
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleCliSubmit} className="flex gap-2">
              <label htmlFor="sre-cli-input" className="sr-only">
                SRE Diagnostic CLI Command
              </label>
              <input
                id="sre-cli-input"
                type="text"
                disabled={isReadOnly || isRunningCommand}
                value={commandInput}
                onChange={(e) => setCommandInput(e.target.value)}
                placeholder="kubectl get pods | terraform lock-info | help"
                className="min-h-8 flex-1 rounded border border-[var(--surface-border)] bg-black px-2.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
              />
              <button
                type="submit"
                disabled={isReadOnly || isRunningCommand || !commandInput.trim()}
                className="min-h-8 rounded bg-[var(--track-accent)] px-3 py-1 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
              >
                {isRunningCommand ? "Running..." : "Run CLI"}
              </button>
            </form>
          </div>
        )}

        {activeTab === "logs" && (
          <div className="space-y-3">
            <div className="flex justify-end">
              <button
                type="button"
                onClick={onInspectLogs}
                disabled={isReadOnly}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                Record Log Inspection
              </button>
            </div>
            <ul className="space-y-1.5">
              {(Array.isArray(logs) ? logs : []).map((entry) => (
                <li
                  key={entry.id}
                  className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2 font-mono text-[11px]"
                >
                  [{entry.level}] {entry.service}: {entry.message}
                </li>
              ))}
            </ul>
            <p className="text-[11px] font-semibold text-[var(--text-muted)]">
              Recorded Events ({events.length})
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
