"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

function formatClock(totalSeconds) {
  const clamped = Math.max(0, Math.floor(totalSeconds));
  const mins = String(Math.floor(clamped / 60)).padStart(2, "0");
  const secs = String(clamped % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

export function WorkspaceTaskPanel({
  session,
  onRefreshSession,
  onSubmitWork,
  onEvaluateWork,
  isRefreshing,
  isSubmitting,
  isEvaluating,
  hasUnsavedDraft,
}) {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    if (session.status !== "ACTIVE") return undefined;
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [session.status]);

  // Compute remaining SLA anchored to server started_at so browser refreshes always match backend truth.
  const startedMs = Date.parse(session.started_at);
  const slaTotal = session.scenario?.sla_seconds || 0;
  const elapsedSeconds = Number.isFinite(startedMs)
    ? Math.max(session.elapsed_seconds || 0, Math.floor((nowMs - startedMs) / 1000))
    : session.elapsed_seconds || 0;
  const remainingSeconds =
    session.status === "ACTIVE"
      ? Math.max(0, slaTotal - elapsedSeconds)
      : session.sla_remaining_seconds || 0;
  const burnPerMin = Number(session.scenario?.burn_rate_per_min || 0);
  const accruedBurn =
    session.status === "ACTIVE"
      ? ((elapsedSeconds / 60) * burnPerMin).toFixed(2)
      : Number(session.burn_cost_accrued || 0).toFixed(2);

  const task = session.scenario?.initial_codebase?.task || {};
  const criteria = Array.isArray(task.acceptance_criteria) ? task.acceptance_criteria : [];
  const timeline = Array.isArray(session.unlocked_timeline_events) ? session.unlocked_timeline_events : [];

  return (
    <div className="space-y-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
      <div className="space-y-2 border-b border-[var(--surface-border)] pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="rounded border border-[var(--surface-border)] bg-[var(--track-accent-soft)] px-2 py-0.5 text-xs font-semibold text-[var(--text-primary)]">
            {session.status}
          </span>
          <button
            type="button"
            onClick={onRefreshSession}
            disabled={isRefreshing}
            className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
          >
            {isRefreshing ? "Syncing..." : "Sync SLA"}
          </button>
        </div>

        <h1 className="text-lg font-semibold leading-snug text-[var(--text-primary)]">
          {session.scenario?.title}
        </h1>
        <p className="text-xs text-[var(--text-muted)]">{session.scenario?.summary}</p>
      </div>

      <dl className="grid grid-cols-2 gap-2 rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3 text-xs">
        <div>
          <dt className="text-[var(--text-muted)]">SLA Remaining</dt>
          <dd className="mt-0.5 font-mono text-sm font-semibold text-[var(--text-primary)]">
            {formatClock(remainingSeconds)}
          </dd>
        </div>
        <div>
          <dt className="text-[var(--text-muted)]">Burn Accrued</dt>
          <dd className="mt-0.5 font-mono text-sm font-semibold text-[var(--text-primary)]">
            ${accruedBurn}
          </dd>
        </div>
      </dl>

      {task.objective && (
        <div className="space-y-1.5">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Objective
          </h2>
          <p className="text-xs leading-5 text-[var(--text-primary)]">{task.objective}</p>
        </div>
      )}

      {criteria.length > 0 && (
        <div className="space-y-1.5">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Acceptance Criteria
          </h2>
          <ul className="list-disc space-y-1 pl-4 text-xs leading-5 text-[var(--text-muted)]">
            {criteria.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="space-y-2 border-t border-[var(--surface-border)] pt-3">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          Scenario Timeline
        </h2>
        {timeline.length === 0 ? (
          <p className="text-xs text-[var(--text-muted)]">No scenario events unlocked yet.</p>
        ) : (
          <ul className="space-y-2">
            {timeline.map((evt) => (
              <li
                key={evt.id}
                className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2 text-xs"
              >
                <p className="font-medium text-[var(--text-primary)]">
                  [{String(evt.severity || "info").toUpperCase()}] {evt.title}
                </p>
                <p className="mt-0.5 text-[var(--text-muted)]">{evt.detail}</p>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="space-y-2 border-t border-[var(--surface-border)] pt-3">
        {hasUnsavedDraft && session.status === "ACTIVE" && (
          <p className="text-xs text-amber-800">
            Note: Unsaved editor changes will be included when you submit.
          </p>
        )}
        {session.status === "ACTIVE" && (
          <button
            type="button"
            onClick={onSubmitWork}
            disabled={isSubmitting}
            className="min-h-11 w-full rounded-md bg-[var(--track-accent)] px-4 py-2 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            {isSubmitting ? "Submitting..." : "Submit Work"}
          </button>
        )}
        {session.status === "SUBMITTED" && (
          <button
            type="button"
            onClick={onEvaluateWork}
            disabled={isEvaluating || !onEvaluateWork}
            className="min-h-11 w-full rounded-md bg-[var(--track-accent)] px-4 py-2 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
          >
            {isEvaluating ? "Running isolated verification..." : "Run Verification & Scorecard"}
          </button>
        )}
        {session.status === "EVALUATED" && (
          <Link
            href={`/workspace/${session.id}/scorecard`}
            className="inline-flex min-h-11 w-full items-center justify-center rounded-md bg-[var(--track-accent)] px-4 py-2 text-xs font-medium text-white hover:opacity-90"
          >
            View Scorecard
          </Link>
        )}
        {session.submitted_at && (
          <p className="text-xs text-[var(--text-muted)]">
            Submitted at: {new Date(session.submitted_at).toLocaleString()}
          </p>
        )}
      </div>
    </div>
  );
}
