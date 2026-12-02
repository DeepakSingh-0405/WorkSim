"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { listMySessions, listScenarios, startOrResumeSession, updateMyTrack } from "../lib/api";
import { TRACKS, getTrackById } from "../lib/tracks";
import { AppShell } from "./AppShell";

export function TrackDashboard({ userEmail, accessToken, initialProfile, initialLoadError }) {
  const router = useRouter();
  const [selectedTrack, setSelectedTrack] = useState(initialProfile?.selected_track || null);
  const [pendingTrack, setPendingTrack] = useState(null);
  const [scenarioState, setScenarioState] = useState({ track: null, items: [], error: "" });
  const [sessionHistoryState, setSessionHistoryState] = useState({
    loadedToken: null,
    items: [],
    error: "",
  });
  const [startingScenarioId, setStartingScenarioId] = useState(null);
  const [statusMessage, setStatusMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState(initialLoadError || "");

  const activeTrackMeta = getTrackById(selectedTrack);
  const scenariosLoading = Boolean(
    selectedTrack && accessToken && scenarioState.track !== selectedTrack,
  );
  const scenarios =
    selectedTrack && accessToken && scenarioState.track === selectedTrack
      ? scenarioState.items
      : [];
  const scenariosError =
    selectedTrack && accessToken && scenarioState.track === selectedTrack
      ? scenarioState.error
      : "";

  const sessionsLoading = Boolean(
    accessToken && sessionHistoryState.loadedToken !== accessToken,
  );
  const sessionHistory =
    accessToken && sessionHistoryState.loadedToken === accessToken
      ? sessionHistoryState.items
      : [];
  const sessionHistoryError =
    accessToken && sessionHistoryState.loadedToken === accessToken
      ? sessionHistoryState.error
      : "";

  useEffect(() => {
    if (!accessToken) {
      return undefined;
    }

    const controller = new AbortController();

    listMySessions(accessToken, { signal: controller.signal })
      .then((items) => {
        setSessionHistoryState({
          loadedToken: accessToken,
          items: Array.isArray(items) ? items : [],
          error: "",
        });
      })
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setSessionHistoryState({
          loadedToken: accessToken,
          items: [],
          error: err?.message || "Failed to load session history.",
        });
      });

    return () => controller.abort();
  }, [accessToken]);

  useEffect(() => {
    if (!selectedTrack || !accessToken) {
      return undefined;
    }

    const controller = new AbortController();

    listScenarios(accessToken, selectedTrack, { signal: controller.signal })
      .then((items) => {
        setScenarioState({
          track: selectedTrack,
          items: Array.isArray(items) ? items : [],
          error: "",
        });
      })
      .catch((err) => {
        if (err?.name === "AbortError") return;
        setScenarioState({
          track: selectedTrack,
          items: [],
          error: err?.message || "Failed to load scenarios.",
        });
      });

    return () => controller.abort();
  }, [selectedTrack, accessToken]);

  async function handleSelectTrack(trackId) {
    if (pendingTrack) return;
    if (!accessToken) {
      setErrorMessage("Your session has expired. Sign in again to save track selection.");
      return;
    }

    setPendingTrack(trackId);
    setErrorMessage("");
    setStatusMessage("");

    try {
      const updated = await updateMyTrack(accessToken, trackId);
      setSelectedTrack(updated.selected_track);
      const track = getTrackById(updated.selected_track);
      setStatusMessage(`Selected ${track ? track.name : updated.selected_track} track.`);
    } catch (err) {
      setErrorMessage(err?.message || "Failed to save track selection.");
    } finally {
      setPendingTrack(null);
    }
  }

  async function handleStartScenario(scenarioId) {
    if (startingScenarioId) return;
    if (!accessToken) {
      setErrorMessage("Your session has expired. Sign in again to start a simulation.");
      return;
    }

    setStartingScenarioId(scenarioId);
    setErrorMessage("");

    try {
      const session = await startOrResumeSession(accessToken, scenarioId);
      router.push(`/workspace/${session.id}`);
    } catch (err) {
      setErrorMessage(err?.message || "Failed to start simulation session.");
      setStartingScenarioId(null);
    }
  }

  return (
    <AppShell userEmail={userEmail} activeTrack={selectedTrack}>
      <div className="space-y-8">
        <section className="space-y-2">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Career Track Workspace
          </h1>
          <p className="max-w-2xl text-sm text-[var(--text-muted)]">
            Select a track to configure your simulation shell, rubric weights, and scenario queue. The layout stays
            minimalist today and adapts per track as advanced surfaces are enabled.
          </p>
        </section>

        {errorMessage && (
          <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
            {errorMessage}
          </p>
        )}

        {statusMessage && (
          <p role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900">
            {statusMessage}
          </p>
        )}

        <section aria-labelledby="tracks-heading" className="space-y-4">
          <h2 id="tracks-heading" className="text-base font-medium text-[var(--text-primary)]">
            Available Tracks
          </h2>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {TRACKS.map((track) => {
              const isSelected = selectedTrack === track.id;
              const isSaving = pendingTrack === track.id;

              return (
                <article
                  key={track.id}
                  data-track={track.id}
                  className={`flex flex-col justify-between gap-4 rounded-lg border-2 bg-[var(--surface-card)] p-4 ${
                    isSelected ? "border-[var(--track-accent)]" : "border-[var(--surface-border)]"
                  }`}
                >
                  <header className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-base font-semibold text-[var(--text-primary)]">{track.name}</h3>
                      {isSelected && (
                        <span className="rounded bg-[var(--track-accent-soft)] px-2 py-0.5 text-xs font-medium text-[var(--text-primary)]">
                          Active
                        </span>
                      )}
                    </div>
                    <p className="text-xs font-medium text-[var(--text-muted)]">{track.role}</p>
                  </header>

                  <div className="space-y-3">
                    <p className="text-sm leading-5 text-[var(--text-muted)]">{track.summary}</p>
                    <ul aria-label={`${track.name} workspace tools`} className="flex flex-wrap gap-1.5">
                      {track.tools.map((tool) => (
                        <li
                          key={tool}
                          className="rounded border border-[var(--surface-border)] bg-[var(--surface-subtle)] px-2 py-0.5 text-xs text-[var(--text-muted)]"
                        >
                          {tool}
                        </li>
                      ))}
                    </ul>
                  </div>

                  <footer>
                    <button
                      type="button"
                      onClick={() => handleSelectTrack(track.id)}
                      disabled={Boolean(pendingTrack)}
                      aria-pressed={isSelected}
                      className="min-h-10 w-full rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)] px-3 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--track-accent-soft)] disabled:opacity-50 aria-[pressed=true]:bg-[var(--track-accent)] aria-[pressed=true]:text-white"
                    >
                      {isSaving ? "Saving..." : isSelected ? "Selected Track" : `Select ${track.shortName}`}
                    </button>
                  </footer>
                </article>
              );
            })}
          </div>
        </section>

        <section
          aria-labelledby="scenario-entry-heading"
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="scenario-entry-heading" className="text-base font-medium text-[var(--text-primary)]">
              {activeTrackMeta ? `${activeTrackMeta.name} Scenarios` : "Scenario Queue"}
            </h2>
            {activeTrackMeta && (
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-xs text-[var(--text-muted)]">
                  Surface: {activeTrackMeta.surface.defaultMode} · Planned:{" "}
                  {activeTrackMeta.surface.futureModes.join(", ")}
                </span>
                <Link
                  href={`/learn/${activeTrackMeta.id}`}
                  className="inline-flex min-h-8 items-center rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                >
                  Open {activeTrackMeta.shortName} Learning Hub
                </Link>
              </div>
            )}
          </div>

          {!activeTrackMeta ? (
            <p className="mt-2 text-sm text-[var(--text-muted)]">
              Choose a track above to inspect its scenarios and start a simulation session.
            </p>
          ) : scenariosLoading ? (
            <p className="mt-3 text-sm text-[var(--text-muted)]">Loading scenarios...</p>
          ) : scenariosError ? (
            <p role="alert" className="mt-3 rounded border border-red-300 bg-red-50 p-3 text-xs text-red-800">
              {scenariosError}
            </p>
          ) : scenarios.length === 0 ? (
            <p className="mt-3 text-sm text-[var(--text-muted)]">
              No scenarios are seeded for <strong>{activeTrackMeta.name}</strong> yet. Select{" "}
              <strong>Software Engineering</strong> to launch the first SWE simulation scenario.
            </p>
          ) : (
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {scenarios.map((scenario) => {
                const isStarting = startingScenarioId === scenario.id;
                const slaMinutes = Math.round(scenario.sla_seconds / 60);

                return (
                  <article
                    key={scenario.id}
                    className="flex flex-col justify-between gap-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-bg)] p-4"
                  >
                    <header className="space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="text-base font-semibold text-[var(--text-primary)]">{scenario.title}</h3>
                        <span className="rounded border border-[var(--surface-border)] bg-[var(--surface-card)] px-2 py-0.5 text-xs capitalize text-[var(--text-muted)]">
                          {scenario.difficulty}
                        </span>
                      </div>
                      <p className="text-xs text-[var(--text-muted)]">
                        SLA: {slaMinutes} min · Burn rate: ${Number(scenario.burn_rate_per_min).toFixed(0)}/min
                      </p>
                    </header>

                    <p className="text-sm leading-5 text-[var(--text-muted)]">{scenario.summary}</p>

                    <footer>
                      <button
                        type="button"
                        onClick={() => handleStartScenario(scenario.id)}
                        disabled={Boolean(startingScenarioId)}
                        className="min-h-10 w-full rounded-md bg-[var(--track-accent)] px-4 py-2 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
                      >
                        {isStarting ? "Opening workspace..." : "Start / Resume Simulation"}
                      </button>
                    </footer>
                  </article>
                );
              })}
            </div>
          )}
        </section>

        <section
          aria-labelledby="session-history-heading"
          className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="session-history-heading" className="text-base font-medium text-[var(--text-primary)]">
              Simulation Session History
            </h2>
            <span className="text-xs text-[var(--text-muted)]">
              Resume active simulations or inspect completed scorecards
            </span>
          </div>

          {!accessToken ? (
            <p className="mt-3 text-xs text-[var(--text-muted)]">Sign in to view your simulation history.</p>
          ) : sessionsLoading ? (
            <p className="mt-3 text-xs text-[var(--text-muted)]">Loading session history...</p>
          ) : sessionHistoryError ? (
            <p role="alert" className="mt-3 rounded border border-red-300 bg-red-50 p-3 text-xs text-red-800">
              {sessionHistoryError}
            </p>
          ) : sessionHistory.length === 0 ? (
            <p className="mt-3 text-sm text-[var(--text-muted)]">
              No simulation sessions yet. Start a scenario above to launch your first workspace.
            </p>
          ) : (
            <ul className="mt-4 divide-y divide-[var(--surface-border)]">
              {sessionHistory.map((item) => {
                const matchedScenario = scenarios.find((s) => s.id === item.scenario_id);
                return (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 font-medium text-[var(--text-primary)]">
                        {item.status}
                      </span>
                      <span className="font-medium text-[var(--text-primary)]">
                        {matchedScenario ? matchedScenario.title : item.id}
                      </span>
                      {matchedScenario && (
                        <span className="font-mono text-[11px] text-[var(--text-muted)]">{item.id}</span>
                      )}
                    </div>
                    <p className="text-[var(--text-muted)]">
                      Started: {item.started_at ? new Date(item.started_at).toLocaleString() : "—"}
                      {item.evaluated_at
                        ? ` · Evaluated: ${new Date(item.evaluated_at).toLocaleString()}`
                        : ""}
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {item.status === "EVALUATED" && (
                      <Link
                        href={`/workspace/${item.id}/scorecard`}
                        className="inline-flex min-h-9 items-center rounded-md bg-[var(--track-accent)] px-3 py-1.5 font-medium text-white hover:opacity-90"
                      >
                        View Scorecard
                      </Link>
                    )}
                    <Link
                      href={`/workspace/${item.id}`}
                      className="inline-flex min-h-9 items-center rounded-md border border-[var(--surface-border)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                    >
                      {item.status === "ACTIVE"
                        ? "Resume"
                        : item.status === "SUBMITTED"
                          ? "Evaluate"
                          : "Inspect"}
                    </Link>
                  </div>
                </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  );
}
