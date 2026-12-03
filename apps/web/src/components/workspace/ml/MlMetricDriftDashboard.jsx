"use client";

import { useState } from "react";
import { MlDataPreviewer } from "./MlDataPreviewer";

const ML_TABS = [
  { id: "drift", label: "Metric Drift Dashboard" },
  { id: "data", label: "Data Previewer" },
  { id: "logs", label: "Telemetry & Evidence" },
];

export function MlMetricDriftDashboard({
  driftMetrics,
  datasets,
  logs,
  events,
  onInspectSurface,
  isReadOnly,
}) {
  const [activeTab, setActiveTab] = useState("drift");
  const features = Array.isArray(driftMetrics?.features) ? driftMetrics.features : [];

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
      <div
        role="tablist"
        aria-label="ML diagnostics and dataset tools"
        className="flex flex-nowrap overflow-x-auto border-b border-[var(--surface-border)] px-3"
      >
        {ML_TABS.map((tab) => {
          const selected = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`ml-tab-${tab.id}`}
              aria-selected={selected}
              onClick={() => setActiveTab(tab.id)}
              className="relative shrink-0 whitespace-nowrap px-3 py-2 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[selected=true]:border-b-2 aria-[selected=true]:border-[var(--track-accent)] aria-[selected=true]:text-[var(--text-primary)]"
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        aria-labelledby={`ml-tab-${activeTab}`}
        className="p-4 text-xs"
      >
        {activeTab === "drift" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-3">
                <div className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-1.5">
                  <span className="text-[var(--text-muted)]">PR-AUC: </span>
                  <span className="font-mono font-semibold text-[var(--text-primary)]">
                    {driftMetrics?.baseline_pr_auc ?? "—"} → {driftMetrics?.current_pr_auc ?? "—"}
                  </span>
                </div>
                <div className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-3 py-1.5">
                  <span className="text-[var(--text-muted)]">Calibration ECE: </span>
                  <span className="font-mono font-semibold text-red-800">
                    {driftMetrics?.baseline_ece ?? "—"} → {driftMetrics?.current_ece ?? "—"}
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() =>
                  onInspectSurface("drift_dashboard", driftMetrics?.evaluation_window || "psi")
                }
                disabled={isReadOnly}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                Record Drift Inspection
              </button>
            </div>

            <ul className="space-y-2.5">
              {features.map((item) => {
                const psi = Number(item.psi || 0);
                const status = String(item.status || "OK").toUpperCase();
                const progressId = `psi-${item.feature}`;
                return (
                  <li
                    key={item.feature}
                    className="space-y-1.5 rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label htmlFor={progressId} className="font-mono font-semibold text-[var(--text-primary)]">
                        {item.feature}
                      </label>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-[var(--text-muted)]">
                          PSI {psi.toFixed(2)} · KS {Number(item.ks || 0).toFixed(2)}
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                            status === "CRITICAL"
                              ? "bg-red-100 text-red-900"
                              : status === "WARNING"
                                ? "bg-amber-100 text-amber-900"
                                : "bg-emerald-100 text-emerald-900"
                          }`}
                        >
                          {status}
                        </span>
                      </div>
                    </div>
                    <progress
                      id={progressId}
                      max={100}
                      value={Math.min(100, Math.round(psi * 100))}
                      className="h-2 w-full overflow-hidden rounded accent-[var(--track-accent)]"
                    />
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {activeTab === "data" && (
          <MlDataPreviewer
            datasets={datasets}
            onInspectDataset={(splitKey) => onInspectSurface("dataset_preview", splitKey)}
            isReadOnly={isReadOnly}
          />
        )}

        {activeTab === "logs" && (
          <div className="space-y-4">
            <ul className="space-y-1.5 font-mono">
              {logs.map((entry) => (
                <li
                  key={entry.id}
                  className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2"
                >
                  <span className="mr-2 font-semibold">{`[${entry.level}]`}</span>
                  <span className="mr-2 text-[var(--text-muted)]">{entry.timestamp}</span>
                  <span className="mr-2 font-semibold">{entry.service}:</span>
                  <span>{entry.message}</span>
                </li>
              ))}
            </ul>

            <div className="border-t border-[var(--surface-border)] pt-3">
              <p className="mb-2 font-medium text-[var(--text-primary)]">
                Recorded Evidence ({events.length})
              </p>
              <ul className="max-h-36 space-y-1 overflow-y-auto font-mono text-[11px]">
                {events.map((evt, idx) => (
                  <li key={`${evt.type}-${idx}`} className="text-[var(--text-muted)]">
                    {evt.timestamp ? new Date(evt.timestamp).toLocaleTimeString() : ""} · {evt.type}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
