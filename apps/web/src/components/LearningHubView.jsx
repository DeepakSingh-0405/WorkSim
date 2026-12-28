"use client";

import Link from "next/link";
import { useState } from "react";
import { markLearningResourceStudied } from "../lib/api";
import { getTrackById } from "../lib/tracks";
import { AppShell } from "./AppShell";

function slugifyDimension(name) {
  return name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

export function LearningHubView({
  userEmail,
  accessToken,
  initialHub,
  trackId,
  initialQuery = "",
}) {
  const [hub, setHub] = useState(initialHub);
  const [pendingResourceId, setPendingResourceId] = useState(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [selectedDimension, setSelectedDimension] = useState("ALL");
  const [searchQuery, setSearchQuery] = useState(initialQuery);

  const track = getTrackById(trackId);
  const resources = Array.isArray(hub?.resources) ? hub.resources : [];
  const skillEntries = Object.entries(hub?.skill_scores || {});
  const dimensions = Array.from(new Set(resources.map((item) => item.dimension)));

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const visibleResources = resources.filter((item) => {
    if (selectedDimension !== "ALL" && item.dimension !== selectedDimension) return false;
    if (!normalizedQuery) return true;
    const haystack = `${item.title} ${item.topic} ${item.dimension} ${item.summary}`.toLowerCase();
    return haystack.includes(normalizedQuery);
  });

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
    <AppShell userEmail={userEmail} activeTrack={trackId} accessToken={accessToken}>
      <div className="space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--surface-border)] pb-5">
          <div className="space-y-1">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Learning Hub · Dedicated Track Curriculum
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              {track ? `${track.name} Learning Hub` : "Learning Hub"}
            </h1>
            <p className="max-w-2xl text-sm text-[var(--text-muted)]">
              Search curated references aligned to your track rubrics. Automated external resource scraping integrates here in Chunk F9.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href="/resources"
              className="inline-flex min-h-10 items-center rounded border border-[var(--surface-border)] bg-black px-3 py-2 text-xs font-medium text-white hover:border-white"
            >
              Suggested Resources
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex min-h-10 items-center rounded bg-white px-4 py-2 text-xs font-medium text-black hover:opacity-90"
            >
              Back to Dashboard
            </Link>
          </div>
        </header>

        {errorMessage && (
          <p role="alert" className="rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
            {errorMessage}
          </p>
        )}

        {/* Search & Scraping Readiness Bar */}
        <section
          aria-label="Search Learning Hub resources"
          className="rounded border border-[var(--surface-border)] bg-black p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              type="search"
              aria-label="Filter track resources"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={`Search ${track?.shortName || trackId} resources by topic, title, or rubric...`}
              className="min-h-10 min-w-[220px] flex-1 rounded border border-[var(--surface-border)] bg-black px-3 text-xs text-white placeholder:text-[var(--text-muted)]"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="min-h-10 rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs text-white hover:border-white"
              >
                Clear
              </button>
            )}
            <span className="rounded border border-[var(--surface-border)] px-2.5 py-1.5 font-mono text-[10px] text-[var(--text-muted)]">
              Live Scraping: Scheduled (F9)
            </span>
          </div>
        </section>

        {skillEntries.length > 0 && (
          <section
            aria-labelledby="skill-graph-heading"
            className="rounded border border-[var(--surface-border)] bg-black p-4"
          >
            <h2 id="skill-graph-heading" className="text-sm font-semibold text-white">
              Your Current Rubric Snapshot
            </h2>
            <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {skillEntries.map(([dimension, rawScore]) => {
                const score = Number(rawScore || 0);
                const progressId = `skill-${slugifyDimension(dimension)}`;
                return (
                  <li key={dimension} className="space-y-1">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <label htmlFor={progressId} className="font-medium text-white">
                        {dimension}
                      </label>
                      <span className="font-mono text-[var(--text-muted)]">{score.toFixed(0)}%</span>
                    </div>
                    <progress
                      id={progressId}
                      max={100}
                      value={score}
                      className="h-1.5 w-full overflow-hidden rounded accent-white"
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
              className={`min-h-9 rounded border px-3 py-1.5 text-xs font-medium ${
                selectedDimension === "ALL"
                  ? "border-white bg-white text-black"
                  : "border-[var(--surface-border)] bg-black text-[var(--text-muted)] hover:border-white hover:text-white"
              }`}
            >
              All Dimensions ({resources.length})
            </button>
            {dimensions.map((dimension) => (
              <button
                key={dimension}
                type="button"
                onClick={() => setSelectedDimension(dimension)}
                className={`min-h-9 rounded border px-3 py-1.5 text-xs font-medium ${
                  selectedDimension === dimension
                    ? "border-white bg-white text-black"
                    : "border-[var(--surface-border)] bg-black text-[var(--text-muted)] hover:border-white hover:text-white"
                }`}
              >
                {dimension}
              </button>
            ))}
          </div>
        )}

        {visibleResources.length === 0 ? (
          <section className="rounded border border-[var(--surface-border)] bg-black p-6">
            <p className="text-sm text-[var(--text-muted)]">
              No resources match <strong>{searchQuery || selectedDimension}</strong> in{" "}
              <strong>{track?.name || trackId}</strong>.
            </p>
          </section>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {visibleResources.map((resource) => {
              const isUpdating = pendingResourceId === resource.id;

              return (
                <article
                  key={resource.id}
                  className={`flex flex-col justify-between gap-4 rounded border bg-black p-5 ${
                    resource.recommended ? "border-white" : "border-[var(--surface-border)]"
                  }`}
                >
                  <div className="space-y-3">
                    <header className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                        <span className="rounded border border-[var(--surface-border)] px-2 py-0.5 text-white">
                          {resource.dimension}
                        </span>
                        <span className="capitalize text-[var(--text-muted)]">
                          {resource.difficulty} · {resource.estimated_reading_minutes} min
                        </span>
                        {resource.recommended && (
                          <span className="rounded border border-amber-400/50 px-2 py-0.5 text-amber-300">
                            Skill Gap Target
                          </span>
                        )}
                        {resource.studied && (
                          <span className="rounded border border-emerald-400/50 px-2 py-0.5 text-emerald-400">
                            Studied
                          </span>
                        )}
                      </div>
                      <h2 className="text-base font-semibold text-white">{resource.title}</h2>
                    </header>

                    <p className="text-sm leading-5 text-[var(--text-muted)]">{resource.summary}</p>

                    {resource.snippet && (
                      <blockquote className="rounded border border-[var(--surface-border)] bg-black p-2.5 text-xs italic text-white">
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
                      className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-white hover:border-white"
                    >
                      Read Source ↗
                    </a>

                    <button
                      type="button"
                      onClick={() => handleToggleStudied(resource)}
                      disabled={Boolean(pendingResourceId)}
                      className={`min-h-9 rounded px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
                        resource.studied
                          ? "border border-emerald-400/50 bg-black text-emerald-400 hover:border-emerald-300"
                          : "bg-white text-black hover:opacity-90"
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
