"use client";

import Link from "next/link";
import { useState } from "react";
import { markLearningResourceStudied } from "../lib/api";
import { getTrackById } from "../lib/tracks";
import { AppShell } from "./AppShell";

export function SuggestedResourcesView({
  userEmail,
  accessToken,
  trackId,
  initialHub,
  initialRecommendations,
}) {
  const [hub, setHub] = useState(initialHub);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [pendingId, setPendingId] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  const track = getTrackById(trackId);
  const studiedSet = new Set(hub?.studied_resource_ids || []);
  const query = searchQuery.trim().toLowerCase();

  const visibleItems = initialRecommendations.filter((item) => {
    const isStudied = studiedSet.has(item.resourceId);
    if (statusFilter === "UNREAD" && isStudied) return false;
    if (statusFilter === "STUDIED" && !isStudied) return false;
    if (!query) return true;
    const text = `${item.title} ${item.dimension} ${item.scenarioTitle} ${item.summary}`.toLowerCase();
    return text.includes(query);
  });

  async function handleToggleStudied(resourceId, currentlyStudied) {
    if (!accessToken || pendingId) return;
    setPendingId(resourceId);
    setErrorMsg("");
    try {
      const updated = await markLearningResourceStudied(
        accessToken,
        trackId,
        resourceId,
        !currentlyStudied,
      );
      setHub(updated);
    } catch (err) {
      setErrorMsg(err?.message || "Failed to update studied state.");
    } finally {
      setPendingId(null);
    }
  }

  return (
    <AppShell userEmail={userEmail} activeTrack={trackId} accessToken={accessToken}>
      <div className="space-y-6">
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--surface-border)] pb-5">
          <div className="space-y-1">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
              Remediation Archive · {track ? track.name : trackId}
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              Suggested Resources from Previous Simulations
            </h1>
            <p className="max-w-2xl text-sm text-[var(--text-muted)]">
              Every resource recommended across your past evaluated {track?.shortName || trackId} runs, linked directly to its scorecard.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href={`/learn/${trackId}`}
              className="inline-flex min-h-10 items-center rounded border border-[var(--surface-border)] bg-black px-3 py-2 text-xs font-medium text-white hover:border-white"
            >
              Open Learning Hub
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex min-h-10 items-center rounded bg-white px-4 py-2 text-xs font-medium text-black hover:opacity-90"
            >
              Back to Dashboard
            </Link>
          </div>
        </header>

        {errorMsg && (
          <p role="alert" className="rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
            {errorMsg}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--surface-border)] bg-black p-4">
          <input
            type="search"
            aria-label="Filter suggested resources"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filter by simulation name, resource title, or dimension..."
            className="min-h-10 min-w-[220px] flex-1 rounded border border-[var(--surface-border)] bg-black px-3 text-xs text-white placeholder:text-[var(--text-muted)]"
          />

          <div role="group" aria-label="Study status filter" className="flex flex-wrap gap-1.5">
            {[
              { id: "ALL", label: `All (${initialRecommendations.length})` },
              { id: "UNREAD", label: "Unread" },
              { id: "STUDIED", label: "Studied" },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                aria-pressed={statusFilter === opt.id}
                onClick={() => setStatusFilter(opt.id)}
                className={`min-h-9 rounded border px-3 py-1.5 text-xs font-medium ${
                  statusFilter === opt.id
                    ? "border-white bg-white text-black"
                    : "border-[var(--surface-border)] bg-black text-[var(--text-muted)] hover:border-white hover:text-white"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {visibleItems.length === 0 ? (
          <section className="rounded border border-[var(--surface-border)] bg-black p-6">
            <p className="text-sm text-[var(--text-muted)]">
              No suggested resources recorded yet. Complete and evaluate a simulation to generate targeted remediation recommendations.
            </p>
          </section>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {visibleItems.map((item) => {
              const isStudied = studiedSet.has(item.resourceId);
              const isUpdating = pendingId === item.resourceId;

              return (
                <article
                  key={item.key}
                  className="flex flex-col justify-between gap-4 rounded border border-[var(--surface-border)] bg-black p-5"
                >
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                      <span className="rounded border border-[var(--surface-border)] px-2 py-0.5 text-white">
                        {item.dimension}
                      </span>
                      <span className="text-[var(--text-muted)]">
                        {item.minutes ? `${item.minutes} min` : "Reference"} · Score {item.sessionScore.toFixed(1)}/100
                      </span>
                    </div>

                    <h2 className="text-base font-semibold text-white">{item.title}</h2>
                    {item.summary && (
                      <p className="text-xs leading-5 text-[var(--text-muted)]">{item.summary}</p>
                    )}

                    <p className="font-mono text-[11px] text-[var(--text-muted)]">
                      Recommended after:{" "}
                      <Link
                        href={`/workspace/${item.sessionId}/scorecard`}
                        className="text-white underline"
                      >
                        {item.scenarioTitle}
                      </Link>
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--surface-border)] pt-3">
                    {item.sourceUrl ? (
                      <a
                        href={item.sourceUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-white hover:border-white"
                      >
                        Read Source ↗
                      </a>
                    ) : (
                      <Link
                        href={`/workspace/${item.sessionId}/scorecard`}
                        className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-white hover:border-white"
                      >
                        Inspect Scorecard
                      </Link>
                    )}

                    <button
                      type="button"
                      onClick={() => handleToggleStudied(item.resourceId, isStudied)}
                      disabled={Boolean(pendingId)}
                      className={`min-h-9 rounded px-3 py-1.5 text-xs font-medium disabled:opacity-50 ${
                        isStudied
                          ? "border border-emerald-400/50 bg-black text-emerald-400"
                          : "bg-white text-black hover:opacity-90"
                      }`}
                    >
                      {isUpdating ? "Saving..." : isStudied ? "Studied (Undo)" : "Mark as Studied"}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
