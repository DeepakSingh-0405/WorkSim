"use client";

import Link from "next/link";
import { AppShell } from "../AppShell";

function slugifyDimension(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

export function ScorecardView({ userEmail, session, scorecard }) {
  const trackId = session?.scenario?.track || "swe";
  const weights = session?.scenario?.rubric_weights || {};
  const dimensionEntries = Object.entries(scorecard.dimension_scores || {});
  const verification = scorecard.verification || {};
  const checks = Array.isArray(verification.checks) ? verification.checks : [];
  const overallScore = Number(scorecard.overall_score || 0);
  const events = Array.isArray(session?.current_state?.events) ? session.current_state.events : [];
  const evalEvent = [...events].reverse().find((e) => e?.type === "session_evaluated");
  const workflowThreadId = evalEvent?.payload?.workflow_thread_id || "";
  const feedbackSource = evalEvent?.payload?.feedback_source || "";

  return (
    <AppShell userEmail={userEmail} activeTrack={trackId}>
      <div className="space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5">
          <div className="space-y-1">
            <p className="text-xs font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Evaluation Scorecard · {session?.scenario?.title || "Simulation Session"}
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Overall Score: {overallScore.toFixed(1)} / 100
            </h1>
            <p suppressHydrationWarning className="text-xs text-[var(--text-muted)]">
              Session ID: {session.id} · Evaluated{" "}
              {scorecard.created_at ? new Date(scorecard.created_at).toLocaleString() : ""}
              {workflowThreadId ? ` · Workflow: ${workflowThreadId}` : ""}
              {feedbackSource ? ` (${feedbackSource})` : ""}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <Link
              href={`/workspace/${session.id}`}
              className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
            >
              Inspect Workspace
            </Link>
            <Link
              href={`/learn/${trackId}`}
              className="inline-flex min-h-10 items-center rounded bg-white px-4 py-2 text-xs font-medium text-black hover:opacity-90"
            >
              Open Learning Hub
            </Link>
          </div>
        </header>

        <section
          aria-labelledby="rubric-heading"
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
        >
          <h2 id="rubric-heading" className="text-base font-semibold text-[var(--text-primary)]">
            Rubric Breakdown
          </h2>
          <p className="mt-1 text-xs text-[var(--text-muted)]">
            Computed deterministically from isolated verification checks, evidence logs, communication updates, and SLA timing.
          </p>

          <ul className="mt-4 space-y-4">
            {dimensionEntries.map(([dimension, rawScore]) => {
              const score = Number(rawScore || 0);
              const weight = weights[dimension];
              const progressId = `score-${slugifyDimension(dimension)}`;

              return (
                <li key={dimension} className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <label htmlFor={progressId} className="font-medium text-[var(--text-primary)]">
                      {dimension}
                      {weight !== undefined ? ` (${weight}% weight)` : ""}
                    </label>
                    <span className="font-semibold text-[var(--text-primary)]">{score.toFixed(1)} / 100</span>
                  </div>
                  <progress
                    id={progressId}
                    max={100}
                    value={score}
                    className="h-2.5 w-full overflow-hidden rounded accent-[var(--track-accent)]"
                  />
                </li>
              );
            })}
          </ul>
        </section>

        <div className="grid gap-6 lg:grid-cols-2">
          <section
            aria-labelledby="verification-heading"
            className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 id="verification-heading" className="text-base font-semibold text-[var(--text-primary)]">
                Authoritative Verification
              </h2>
              <span
                className={`rounded border px-2 py-0.5 font-mono text-xs font-medium ${
                  verification.passed
                    ? "border-emerald-400/50 text-emerald-400"
                    : "border-red-400/50 text-red-400"
                }`}
              >
                {verification.status || (verification.passed ? "PASSED" : "FAILED")} (
                {verification.passed_count ?? 0}/{verification.total_count ?? checks.length})
              </span>
            </div>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Runner: {verification.runner || "vercel-sandbox"} ·{" "}
              {verification.runner === "ml-deterministic"
                ? "Deterministic ML artifact & rubric checks"
                : verification.runner === "pm-deterministic"
                  ? "Deterministic PM PRD, prioritization & metrics checks"
                  : verification.runner === "sales-deterministic"
                    ? "Deterministic CPQ margin, MEDDIC & deal checks"
                    : verification.runner === "devops-deterministic"
                      ? "Deterministic SRE infra, alerting & post-mortem checks"
                      : "Network disabled during test execution (isolated sandbox)"}
            </p>

            {checks.length === 0 ? (
              <p className="mt-4 text-xs text-[var(--text-muted)]">No individual check details recorded.</p>
            ) : (
              <ul className="mt-4 space-y-2.5 text-xs">
                {checks.map((check) => (
                  <li
                    key={check.name}
                    className="rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-medium text-[var(--text-primary)]">{check.name}</span>
                      <span
                        className={`rounded border px-1.5 py-0.5 font-mono text-[11px] font-medium ${
                          check.passed ? "border-emerald-400/50 text-emerald-400" : "border-red-400/50 text-red-400"
                        }`}
                      >
                        {check.passed ? "PASS" : "FAIL"}
                      </span>
                    </div>
                    {check.detail && <p className="mt-1 text-[var(--text-muted)]">{check.detail}</p>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section
            aria-labelledby="feedback-heading"
            className="space-y-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
          >
            <h2 id="feedback-heading" className="text-base font-semibold text-[var(--text-primary)]">
              Evidence-Cited Feedback &amp; Next Steps
            </h2>
            <p className="whitespace-pre-wrap text-sm leading-6 text-[var(--text-primary)]">
              {scorecard.qualitative_feedback}
            </p>

            <div className="border-t border-[var(--surface-border)] pt-4">
              <p className="text-xs text-[var(--text-muted)]">
                {scorecard.remediation_resource_ids?.length > 0
                  ? `${scorecard.remediation_resource_ids.length} targeted Learning Hub resource(s) recommended based on your lowest-scoring dimensions.`
                  : "All dimensions scored strongly. Review advanced canonical resources in the Learning Hub."}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <Link
                  href={`/learn/${trackId}`}
                  className="inline-flex min-h-9 items-center rounded bg-white px-3 py-1.5 text-xs font-medium text-black hover:opacity-90"
                >
                  Review Recommended Resources
                </Link>
                <Link
                  href="/resources"
                  className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-white hover:border-white"
                >
                  Suggested Resources Archive
                </Link>
                <Link
                  href="/dashboard"
                  className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-white hover:border-white"
                >
                  Back to Dashboard
                </Link>
              </div>
            </div>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
