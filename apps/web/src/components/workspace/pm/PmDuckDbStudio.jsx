"use client";

import { useEffect, useId, useRef, useState } from "react";

function formatCellValue(value) {
  if (value === null || value === undefined) return "NULL";
  if (typeof value === "bigint") return value.toString();
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function PmDuckDbStudio({
  analyticsTables,
  presetQueries,
  onRecordSqlEvidence,
  isReadOnly,
}) {
  const presets = Array.isArray(presetQueries) ? presetQueries : [];
  const [sqlText, setSqlText] = useState(
    () =>
      presets[0]?.sql ||
      "SELECT cohort_week, segment, signups, activated_day7 FROM signup_cohorts ORDER BY cohort_week;",
  );
  const [engineStatus, setEngineStatus] = useState("initializing");
  const [engineError, setEngineError] = useState("");
  const [queryError, setQueryError] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const [resultData, setResultData] = useState(null);
  const recordedQueryEvidenceRef = useRef(false);
  const captionId = useId();
  const dbRef = useRef(null);
  const connRef = useRef(null);
  const workerRef = useRef(null);
  const initPromiseRef = useRef(null);

  useEffect(() => {
    let active = true;

    async function initDuckDb() {
      if (!initPromiseRef.current) {
        initPromiseRef.current = (async () => {
          const duckdb = await import("@duckdb/duckdb-wasm");
          const bundles = duckdb.getJsDelivrBundles();
          const bundle = await duckdb.selectBundle(bundles);
          const workerUrl = URL.createObjectURL(
            new Blob([`importScripts("${bundle.mainWorker}");`], {
              type: "text/javascript",
            }),
          );
          const worker = new Worker(workerUrl);
          workerRef.current = worker;

          const logger = new duckdb.ConsoleLogger();
          const db = new duckdb.AsyncDuckDB(logger, worker);
          await db.instantiate(bundle.mainModule, bundle.pthreadWorker);
          URL.revokeObjectURL(workerUrl);

          const conn = await db.connect();
          const tables = analyticsTables && typeof analyticsTables === "object" ? analyticsTables : {};
          for (const [tableName, rows] of Object.entries(tables)) {
            if (!Array.isArray(rows) || rows.length === 0) continue;
            const fileName = `${tableName}.json`;
            await db.registerFileText(fileName, JSON.stringify(rows));
            await conn.insertJSONFromPath(fileName, { name: tableName, create: true });
          }

          dbRef.current = db;
          connRef.current = conn;
          return { db, conn };
        })();
      }

      try {
        await initPromiseRef.current;
        if (active) {
          setEngineStatus("ready");
          setEngineError("");
        }
      } catch (err) {
        initPromiseRef.current = null;
        if (active) {
          setEngineStatus("error");
          setEngineError(
            err?.message || "Could not initialize DuckDB-Wasm browser SQL engine.",
          );
        }
      }
    }

    initDuckDb();
    return () => {
      active = false;
    };
  }, [analyticsTables]);

  async function handleRunQuery() {
    const trimmed = sqlText.trim();
    if (!trimmed || engineStatus !== "ready" || !connRef.current || isRunning) return;
    setIsRunning(true);
    setQueryError("");
    const startMs = performance.now();
    try {
      const table = await connRef.current.query(trimmed);
      const rows = table.toArray().map((row) => row.toJSON());
      const columns =
        table.schema?.fields?.map((field) => field.name) ||
        (rows.length > 0 ? Object.keys(rows[0]) : []);
      const durationMs = Math.max(1, Math.round(performance.now() - startMs));
      setResultData({ columns, rows, durationMs });

      if (!isReadOnly && !recordedQueryEvidenceRef.current && onRecordSqlEvidence) {
        recordedQueryEvidenceRef.current = true;
        await onRecordSqlEvidence(`sql_query (${rows.length} rows)`);
      }
    } catch (err) {
      setQueryError(err?.message || "SQL query failed.");
      setResultData(null);
    } finally {
      setIsRunning(false);
    }
  }

  const tableEntries = Object.entries(analyticsTables || {}).filter(([, rows]) =>
    Array.isArray(rows),
  );
  const columns = resultData?.columns || [];
  const rows = resultData?.rows || [];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span
            className={`rounded px-2 py-0.5 font-medium ${
              engineStatus === "ready"
                ? "bg-emerald-100 text-emerald-900"
                : engineStatus === "error"
                  ? "bg-red-100 text-red-900"
                  : "bg-amber-100 text-amber-900"
            }`}
          >
            DuckDB-Wasm: {engineStatus === "ready" ? "Ready" : engineStatus === "error" ? "Unavailable" : "Loading..."}
          </span>
          <span className="text-[var(--text-muted)]">
            Browser SQL practice engine · Authoritative evaluation runs server-side
          </span>
        </div>

        <button
          type="button"
          onClick={() => onRecordSqlEvidence?.("duckdb_sql_analysis")}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record SQL Analysis
        </button>
      </div>

      {tableEntries.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="font-medium text-[var(--text-muted)]">Loaded tables:</span>
          {tableEntries.map(([name, tblRows]) => (
            <span
              key={name}
              className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2 py-0.5 font-mono text-[var(--text-primary)]"
            >
              {name} ({tblRows.length} rows)
            </span>
          ))}
        </div>
      )}

      {presets.length > 0 && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Preset SQL queries">
          {presets.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => setSqlText(preset.sql)}
              className="min-h-7 rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
            >
              {preset.label}
            </button>
          ))}
        </div>
      )}

      <div className="space-y-2">
        <label htmlFor="duckdb-sql-input" className="block text-xs font-medium text-[var(--text-primary)]">
          SQL Query Editor
        </label>
        <textarea
          id="duckdb-sql-input"
          rows={4}
          value={sqlText}
          onChange={(e) => setSqlText(e.target.value)}
          className="w-full rounded border border-[var(--surface-border)] bg-black p-2 font-mono text-xs text-[var(--text-primary)]"
        />
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleRunQuery}
            disabled={engineStatus !== "ready" || isRunning || !sqlText.trim()}
            className="min-h-8 rounded bg-[var(--track-accent)] px-3 py-1 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            {isRunning ? "Running SQL..." : "Run SQL Query"}
          </button>
          {resultData && (
            <span className="text-[11px] text-[var(--text-muted)]">
              {rows.length} row(s) returned in {resultData.durationMs}ms
            </span>
          )}
        </div>
      </div>

      {engineError && (
        <div role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-900">
          {engineError}
        </div>
      )}
      {queryError && (
        <div role="alert" className="rounded border border-red-300 bg-red-50 px-3 py-2 font-mono text-xs text-red-900">
          {queryError}
        </div>
      )}

      {resultData && (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
          className="max-h-60 overflow-auto rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)]"
        >
          <table className="w-full border-separate border-spacing-0 text-left text-xs">
            <caption
              id={captionId}
              className="border-b border-[var(--surface-border)] bg-[var(--surface-subtle)] px-3 py-1.5 text-left font-medium text-[var(--text-primary)]"
            >
              DuckDB Query Results ({rows.length} rows)
            </caption>
            <thead className="sticky top-0 z-10 bg-[var(--surface-subtle)] text-[var(--text-primary)]">
              <tr>
                {columns.map((col) => (
                  <th
                    key={col}
                    scope="col"
                    className="whitespace-nowrap border-b border-[var(--surface-border)] px-3 py-1.5 font-semibold"
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--surface-border)]">
              {rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-[var(--surface-bg)]">
                  {columns.map((col) => (
                    <td key={col} className="whitespace-nowrap px-3 py-1.5 font-mono text-[11px]">
                      {formatCellValue(row[col])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
