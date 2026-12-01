"use client";

import Link from "next/link";
import { useState } from "react";
import { markLearningResourceStudied } from "../lib/api";
import { getTrackById } from "../lib/tracks";
import { AppShell } from "./AppShell";

function slugifyDimension(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

export function LearningHubView({ userEmail, accessToken, initialHub, trackId }) {
  const [hub, setHub] = useState(initialHub);
  const [pendingResourceId, setPendingResourceId] = useState(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [selectedDimension, setSelectedDimension] = useState("ALL");

  const track = getTrackById(trackId);
  const resources = Array.isArray(hub?.resources) ? hub.resources : [];
  const skillEntries = Object.entries(hub?.skill_scores || {});
  const dimensions = Array.from(new Set(resources.map((item) => item.dimension)));

  const visibleResources =
    selectedDimension === "ALL"
      ? resources
      : resources.filter((item) => item.dimension === selectedDimension);

  async function handleToggleStudied(resource) {
    if (pendingResourceId || !accessToken) return;
    setPendingResourceId(resource.id);
    setErrorMessage("");
    try {
      const updatedHub = await markLearningResourceStudied(
        accessToken,
        trackId,
        resource.id,
        !resource.studied,
      );
      setHub(updatedHub);
    } catch (err) {
      setErrorMessage(err?.message || "Failed to update study progress.");
    } finally {
      setPendingResourceId(null);
    }
  }

  return (
    <AppShell userEmail={userEmail} activeTrack={trackId}>
      <div className="space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              {track ? `${track.name} Learning Hub` : "Learning Hub"}
            </h1>
            <p className="max-w-2xl text-sm text-[var(--text-muted)]">
              Curated canonical references mapped directly to your evaluation rubric dimensions. Lower-scoring skills are
              flagged first.
            </p>
          </div>
          <Link
            href="/dashboard"
            className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
          >
            Back to Dashboard
          </Link>
        </header>

        {errorMessage && (
          <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
            {errorMessage}
          </p>
        )}

        {skillEntries.length > 0 && (
          <section
            aria-labelledby="skill-graph-heading"
            className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-4"
          >
            <h2 id="skill-graph-heading" className="text-sm font-semibold text-[var(--text-primary)]">
              Your Skill Snapshot
            </h2>
            <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {skillEntries.map(([dimension, rawScore]) => {
                const score = Number(rawScore || 0);
                const progressId = `skill-${slugifyDimension(dimension)}`;
                return (
                  <li key={dimension} className="space-y-1">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <label htmlFor={progressId} className="font-medium text-[var(--text-primary)]">
                        {dimension}
                      </label>
                      <span className="text-[var(--text-muted)]">{score.toFixed(0)}%</span>
                    </div>
                    <progress
                      id={progressId}
                      max={100}
                      value={score}
                      className="h-2 w-full overflow-hidden rounded accent-[var(--track-accent)]"
                    />
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        {dimensions.length > 1 && (
          <div className="flex flex-wrap gap-2" role="group" aria-label="Filter resources by rubric dimension">
            <button
              type="button"
              onClick={() => setSelectedDimension("ALL")}
              className={`min-h-9 rounded-md border px-3 py-1.5 text-xs font-medium ${
                selectedDimension === "ALL"
                  ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                  : "border-[var(--surface-border)] bg-[var(--surface-card)] text-[var(--text-muted)]"
              }`}
            >
              All Dimensions ({resources.length})
            </button>
            {dimensions.map((dimension) => (
              <button
                key={dimension}
                type="button"
                onClick={() => setSelectedDimension(dimension)}
                className={`min-h-9 rounded-md border px-3 py-1.5 text-xs font-medium ${
                  selectedDimension === dimension
                    ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--surface-border)] bg-[var(--surface-card)] text-[var(--text-muted)]"
                }`}
              >
                {dimension}
              </button>
            ))}
          </div>
        )}

        {visibleResources.length === 0 ? (
          <section className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-6">
            <p className="text-sm text-[var(--text-muted)]">
              No canonical resources are seeded for <strong>{track?.name || trackId}</strong> yet. Select{" "}
              <Link href="/learn/swe" className="underline text-[var(--text-primary)]">
                Software Engineering
              </Link>{" "}
              to study the active SWE curriculum.
            </p>
          </section>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {visibleResources.map((resource) => {
              const isUpdating = pendingResourceId === resource.id;

              return (
                <article
                  key={resource.id}
                  className={`flex flex-col justify-between gap-4 rounded-lg border bg-[var(--surface-card)] p-5 ${
                    resource.recommended ? "border-[var(--track-accent)]" : "border-[var(--surface-border)]"
                  }`}
                >
                  <div className="space-y-3">
                    <header className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2 text-[11px]">
                        <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 font-medium text-[var(--text-primary)]">
                          {resource.dimension}
                        </span>
                        <span className="capitalize text-[var(--text-muted)]">
                          {resource.difficulty} · {resource.estimated_reading_minutes} min
                        </span>
                        {resource.recommended && (
                          <span className="rounded bg-amber-100 px-2 py-0.5 font-medium text-amber-900">
                            Recommended for Gap
                          </span>
                        )}
                        {resource.studied && (
                          <span className="rounded bg-emerald-100 px-2 py-0.5 font-medium text-emerald-900">
                            Studied
                          </span>
                        )}
                      </div>
                      <h2 className="text-base font-semibold text-[var(--text-primary)]">{resource.title}</h2>
                    </header>

                    <p className="text-sm leading-5 text-[var(--text-muted)]">{resource.summary}</p>

                    {resource.snippet && (
                      <blockquote className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5 text-xs italic text-[var(--text-primary)]">
                        {resource.snippet}
                      </blockquote>
                    )}

                    {Array.isArray(resource.takeaways) && resource.takeaways.length > 0 && (
                      <ul className="list-disc space-y-1 pl-4 text-xs text-[var(--text-muted)]">
                        {resource.takeaways.map((point) => (
                          <li key={point}>{point}</li>
                        ))}
                      </ul>
                    )}
                  </div>

                  <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--surface-border)] pt-3">
                    <a
                      href={resource.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-9 items-center rounded-md border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                    >
                      Read Source Reference
                    </a>

                    <button
                      type="button"
                      onClick={() => handleToggleStudied(resource)}
                      disabled={Boolean(pendingResourceId)}
                      className={`min-h-9 rounded-md px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
                        resource.studied
                          ? "border border-emerald-300 bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                          : "bg-[var(--track-accent)] text-white hover:opacity-90"
                      }`}
                    >
                      {isUpdating
                        ? "Saving..."
                        : resource.studied
                          ? "Studied (Undo)"
                          : "Mark as Studied"}
                    </button>
                  </footer>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
