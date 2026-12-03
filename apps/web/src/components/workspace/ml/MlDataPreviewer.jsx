"use client";

import { useId, useState } from "react";

export function MlDataPreviewer({ datasets, onInspectDataset, isReadOnly }) {
  const splitKeys = Object.keys(datasets || {});
  const [selectedSplit, setSelectedSplit] = useState(() => splitKeys[1] || splitKeys[0] || "");
  const captionId = useId();

  const currentSplitKey =
    selectedSplit && datasets?.[selectedSplit] ? selectedSplit : splitKeys[0] || "";
  const activeDataset = datasets?.[currentSplitKey];
  const rows = Array.isArray(activeDataset?.rows) ? activeDataset.rows : [];
  const columns = rows.length > 0 ? Object.keys(rows[0]) : [];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Dataset split selection">
          {splitKeys.map((key) => {
            const ds = datasets[key];
            const active = key === currentSplitKey;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSelectedSplit(key)}
                className={`min-h-8 rounded border px-2.5 py-1 text-xs font-medium ${
                  active
                    ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--surface-border)] bg-[var(--surface-card)] text-[var(--text-muted)]"
                }`}
              >
                {ds?.label || key}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          onClick={() => onInspectDataset(currentSplitKey)}
          disabled={isReadOnly || !currentSplitKey}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record Dataset Inspection
        </button>
      </div>

      {rows.length === 0 ? (
        <p className="text-xs text-[var(--text-muted)]">No dataset sample rows configured.</p>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
          className="max-h-64 overflow-auto rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)]"
        >
          <table className="w-full border-separate border-spacing-0 text-left text-xs">
            <caption
              id={captionId}
              className="border-b border-[var(--surface-border)] bg-[var(--surface-subtle)] px-3 py-1.5 text-left font-medium text-[var(--text-primary)]"
            >
              {activeDataset?.label || currentSplitKey} ({rows.length} sample rows)
            </caption>
            <thead className="sticky top-0 z-10 bg-[var(--surface-subtle)] text-[var(--text-primary)]">
              <tr>
                {columns.map((col) => (
                  <th
                    key={col}
                    scope="col"
                    className="whitespace-nowrap border-b border-[var(--surface-border)] px-3 py-2 font-semibold"
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--surface-border)]">
              {rows.map((row, idx) => (
                <tr key={String(row[columns[0]] || idx)}>
                  {columns.map((col, colIndex) => {
                    const value = String(row[col] ?? "");
                    const isSentinel = col === "device_age_days" && value === "-1";
                    if (colIndex === 0) {
                      return (
                        <th
                          key={col}
                          scope="row"
                          className="sticky left-0 whitespace-nowrap bg-[var(--surface-card)] px-3 py-1.5 font-mono font-semibold text-[var(--text-primary)]"
                        >
                          {value}
                        </th>
                      );
                    }
                    return (
                      <td
                        key={col}
                        className={`whitespace-nowrap px-3 py-1.5 font-mono ${
                          isSentinel ? "bg-red-50 font-semibold text-red-800" : "text-[var(--text-primary)]"
                        }`}
                      >
                        {value}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
