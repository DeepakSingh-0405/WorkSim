"use client";

import { useState } from "react";

const TABS = [
  { id: "logs", label: "Log Tail" },
  { id: "terminal", label: "Simulated Terminal" },
  { id: "events", label: "Recorded Evidence" },
];

export function SweEvidenceTabs({
  logs,
  terminalHistory,
  events,
  onRunCommand,
  onLogFilterInspected,
  isRunningCommand,
  isReadOnly,
}) {
  const [activeTab, setActiveTab] = useState("logs");
  const [logQuery, setLogQuery] = useState("");
  const [commandInput, setCommandInput] = useState("");

  const normalizedQuery = logQuery.trim().toLowerCase();
  const filteredLogs = logs.filter((entry) => {
    if (!normalizedQuery) return true;
    const text = `${entry.level} ${entry.service} ${entry.message}`.toLowerCase();
    return text.includes(normalizedQuery);
  });

  async function handleTerminalSubmit(event) {
    event.preventDefault();
    const cmd = commandInput.trim();
    if (!cmd || isRunningCommand || isReadOnly) return;
    setCommandInput("");
    await onRunCommand(cmd);
  }

  function handleCommandKeyDown(event) {
    if (event.key === "Enter") {
      event.preventDefault();
      if (event.isComposing || event.keyCode === 229) return;
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div
        role="tablist"
        aria-label="Diagnostic and evidence tools"
        className="flex flex-nowrap items-center gap-1 overflow-x-auto border-b border-[var(--surface-border)] px-3 py-2"
      >
        {TABS.map((tab) => {
          const selected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`ev-tab-${tab.id}`}
              aria-selected={selected}
              onClick={() => setActiveTab(tab.id)}
              className="relative shrink-0 whitespace-nowrap px-3 py-1.5 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[selected=true]:border-b-2 aria-[selected=true]:border-[var(--track-accent)] aria-[selected=true]:text-[var(--text-primary)]"
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        aria-labelledby="ev-tab-logs"
        hidden={activeTab !== "logs"}
      >
        <div className="space-y-3 p-4">
          <search>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!isReadOnly && logQuery.trim()) {
                  onLogFilterInspected(logQuery.trim());
                }
              }}
              className="flex flex-wrap items-end gap-2"
            >
              <div className="flex min-w-48 flex-1 flex-col gap-1">
                <label htmlFor="log-filter-input" className="text-xs font-medium text-[var(--text-muted)]">
                  Filter logs
                </label>
                <input
                  id="log-filter-input"
                  type="search"
                  value={logQuery}
                  onChange={(e) => setLogQuery(e.target.value)}
                  placeholder="Search level, service, or message..."
                  className="min-h-9 rounded border border-[var(--surface-border)] bg-black px-2.5 text-xs text-white placeholder:text-[var(--text-muted)]"
                />
              </div>
              {!isReadOnly && (
                <button
                  type="submit"
                  className="min-h-9 rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                >
                  Record Inspection
                </button>
              )}
            </form>
          </search>

          {filteredLogs.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">No matching log lines.</p>
          ) : (
            <ul className="max-h-56 space-y-1.5 overflow-y-auto font-mono text-xs">
              {filteredLogs.map((entry) => (
                <li
                  key={entry.id}
                  className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2.5 py-1.5"
                >
                  <span className="font-semibold text-[var(--text-primary)]">[{entry.level}]</span>{" "}
                  <span className="text-[var(--text-muted)]">{entry.timestamp}</span>{" "}
                  <span className="font-medium text-[var(--text-primary)]">{entry.service}:</span>{" "}
                  <span className="text-[var(--text-primary)]">{entry.message}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div
        role="tabpanel"
        aria-labelledby="ev-tab-terminal"
        hidden={activeTab !== "terminal"}
      >
        <div className="space-y-3 p-4">
          <p className="text-xs text-[var(--text-muted)]">
            Simulated workspace terminal (safe read-only preview — not a live OS shell). Try:{" "}
            <code>help</code>, <code>ls</code>, <code>logs ERROR</code>, <code>diff</code>, <code>status</code>.
          </p>

          <div className="max-h-48 space-y-2 overflow-y-auto rounded border border-[var(--surface-border)] bg-black p-3 font-mono text-xs text-white">
            {terminalHistory.length === 0 ? (
              <p className="text-[var(--text-muted)]">Ready. Enter a simulated command below.</p>
            ) : (
              terminalHistory.map((item) => (
                <div key={item.id} className="space-y-1">
                  <p className="text-emerald-400">$ {item.command}</p>
                  <pre className="whitespace-pre-wrap text-white">{item.output}</pre>
                </div>
              ))
            )}
          </div>

          <form onSubmit={handleTerminalSubmit} className="flex flex-wrap items-end gap-2">
            <div className="flex min-w-48 flex-1 flex-col gap-1">
              <label htmlFor="sim-terminal-cmd" className="text-xs font-medium text-[var(--text-muted)]">
                Simulated command
              </label>
              <input
                id="sim-terminal-cmd"
                type="text"
                value={commandInput}
                disabled={isReadOnly || isRunningCommand}
                onChange={(e) => setCommandInput(e.target.value)}
                onKeyDown={handleCommandKeyDown}
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="help"
                className="min-h-9 rounded border border-[var(--surface-border)] bg-black px-2.5 font-mono text-xs text-white placeholder:text-[var(--text-muted)] disabled:opacity-50"
              />
            </div>
            <button
              type="submit"
              disabled={isReadOnly || isRunningCommand || !commandInput.trim()}
              className="min-h-9 rounded bg-white px-3 py-1.5 text-xs font-medium text-black hover:opacity-90 disabled:opacity-50"
            >
              {isRunningCommand ? "Running..." : "Run"}
            </button>
          </form>
        </div>
      </div>

      <div
        role="tabpanel"
        aria-labelledby="ev-tab-events"
        hidden={activeTab !== "events"}
      >
        <div className="space-y-2 p-4">
          <p className="text-xs text-[var(--text-muted)]">
            Structured session actions persisted on the server for evaluation ({events.length} recorded).
          </p>
          <ul className="max-h-56 space-y-1.5 overflow-y-auto text-xs">
            {events.map((evt) => (
              <li
                key={evt.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2.5 py-1.5"
              >
                <span className="font-mono font-medium text-[var(--text-primary)]">{evt.type}</span>
                <span className="text-[var(--text-muted)]">
                  {evt.timestamp ? new Date(evt.timestamp).toLocaleTimeString() : ""}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
