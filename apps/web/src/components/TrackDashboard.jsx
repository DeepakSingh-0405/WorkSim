"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  getLearningHub,
  getSessionScorecard,
  listMySessions,
  listScenarios,
  startOrResumeSession,
} from "../lib/api";
import { getTrackById } from "../lib/tracks";
import { AppShell } from "./AppShell";
import { DarkGeoCanvas } from "./DarkGeoCanvas";
import { ScenarioStudioModal } from "./ScenarioStudioModal";

const CATEGORIES = [
  { id: "ALL", label: "All" },
  { id: "curated", label: "Curated" },
  { id: "ai_generated", label: "Studio Audited" },
  { id: "beginner", label: "Beginner" },
  { id: "intermediate", label: "Intermediate" },
  { id: "advanced", label: "Advanced" },
];

export function TrackDashboard({
  userEmail,
  accessToken,
  initialProfile,
  initialLoadError,
}) {
  const router = useRouter();
  const [profile, setProfile] = useState(initialProfile);
  const [loadError, setLoadError] = useState(initialLoadError || "");
  const [actionError, setActionError] = useState("");
  const [scenarios, setScenarios] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [scorecardMap, setScorecardMap] = useState({});
  const [learningHub, setLearningHub] = useState(null);
  const [loadingTrackData, setLoadingTrackData] = useState(false);

  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [studioModalOpen, setStudioModalOpen] = useState(false);
  const [startingScenarioId, setStartingScenarioId] = useState(null);
  const [learnQuery, setLearnQuery] = useState("");

  const activeTrack = profile?.selected_track || "swe";
  const trackMeta = getTrackById(activeTrack) || getTrackById("swe");
  const isTechTrack = trackMeta?.uiFeel === "technical-3d";

  useEffect(() => {
    if (!accessToken || !activeTrack) return undefined;
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- clear previous track data and set loading state cleanly on track change
    setLoadingTrackData(true);
    setScenarios([]);
    setScorecardMap({});
    setLearningHub(null);

    Promise.all([
      listScenarios(accessToken, activeTrack, { signal: controller.signal }),
      listMySessions(accessToken, { signal: controller.signal }),
      getLearningHub(accessToken, activeTrack, { signal: controller.signal }).catch(() => null),
    ])
      .then(async ([scenarioItems, sessionItems, hubData]) => {
        if (controller.signal.aborted) return;
        const safeScenarios = Array.isArray(scenarioItems) ? scenarioItems : [];
        const safeSessions = Array.isArray(sessionItems) ? sessionItems : [];
        setScenarios(safeScenarios);
        setSessions(safeSessions);
        setLearningHub(hubData);

        const trackScenarioIds = new Set(safeScenarios.map((s) => s.id));
        const trackEvaluated = safeSessions
          .filter((s) => s.status === "EVALUATED" && trackScenarioIds.has(s.scenario_id))
          .slice(0, 12);

        if (trackEvaluated.length === 0) {
          setScorecardMap({});
          return;
        }

        const results = await Promise.allSettled(
          trackEvaluated.map((sess) =>
            getSessionScorecard(accessToken, sess.id, { signal: controller.signal }),
          ),
        );
        if (controller.signal.aborted) return;

        const nextMap = {};
        trackEvaluated.forEach((sess, idx) => {
          const r = results[idx];
          if (r.status === "fulfilled" && r.value) {
            nextMap[sess.id] = r.value;
          }
        });
        setScorecardMap(nextMap);
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setLoadError(err?.message || "Failed to load track dashboard data.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingTrackData(false);
        }
      });

    return () => controller.abort();
  }, [accessToken, activeTrack]);

  const scenarioById = useMemo(
    () => Object.fromEntries(scenarios.map((s) => [s.id, s])),
    [scenarios],
  );

  const trackSessions = useMemo(
    () => sessions.filter((sess) => Boolean(scenarioById[sess.scenario_id])),
    [sessions, scenarioById],
  );

  const activeSessionByScenario = useMemo(() => {
    const map = {};
    for (const sess of trackSessions) {
      if (sess.status === "ACTIVE" && !map[sess.scenario_id]) {
        map[sess.scenario_id] = sess;
      }
    }
    return map;
  }, [trackSessions]);

  const filteredScenarios = useMemo(() => {
    if (categoryFilter === "ALL") return scenarios;
    if (categoryFilter === "curated" || categoryFilter === "ai_generated") {
      return scenarios.filter((s) => (s.source || "curated") === categoryFilter);
    }
    return scenarios.filter((s) => s.difficulty === categoryFilter);
  }, [scenarios, categoryFilter]);

  const rubricSummary = useMemo(() => {
    const weights = trackMeta?.rubric || [];
    const scores = learningHub?.skill_scores || {};

    const rows = weights.map((item) => {
      const raw = scores[item.dimension];
      const hasVal = raw !== undefined && raw !== null;
      return {
        dimension: item.dimension,
        weight: item.weight,
        score: hasVal ? Number(raw) : 0,
        hasVal,
      };
    });

    const hasScores = rows.some((r) => r.hasVal);
    const totalWeight = rows.reduce((sum, r) => sum + Number(r.weight || 0), 0);
    const weightedTotal = rows.reduce((sum, r) => sum + r.score * Number(r.weight || 0), 0);
    const overallAvg = totalWeight > 0 && hasScores ? weightedTotal / totalWeight : 0;
    return { rows, overallAvg, hasScores };
  }, [trackMeta, learningHub]);

  const suggestedFromPrevious = useMemo(() => {
    const resourceIndex = Object.fromEntries(
      (learningHub?.resources || []).map((r) => [r.id, r]),
    );
    const entries = [];
    for (const sess of trackSessions) {
      if (sess.status !== "EVALUATED") continue;
      const sc = scorecardMap[sess.id];
      if (!sc || !Array.isArray(sc.remediation_resource_ids)) continue;
      const scenarioTitle = scenarioById[sess.scenario_id]?.title || "Evaluated Simulation";
      for (const resId of sc.remediation_resource_ids) {
        const resObj = resourceIndex[resId];
        entries.push({
          key: `${sess.id}-${resId}`,
          sessionId: sess.id,
          scenarioTitle,
          sessionScore: Number(sc.overall_score || 0),
          resourceId: resId,
          title: resObj?.title || `Resource ${resId.slice(0, 8)}`,
          dimension: resObj?.dimension || "Skill Remediation",
          minutes: resObj?.estimated_reading_minutes || null,
          sourceUrl: resObj?.source_url || "",
          studied: Boolean(resObj?.studied),
        });
      }
    }
    return entries;
  }, [trackSessions, scorecardMap, learningHub, scenarioById]);

  async function handleStartScenario(scenarioId) {
    if (!accessToken || startingScenarioId) return;
    setStartingScenarioId(scenarioId);
    setActionError("");
    try {
      const session = await startOrResumeSession(accessToken, scenarioId);
      router.push(`/workspace/${session.id}`);
    } catch (err) {
      setActionError(err?.message || "Failed to launch simulation.");
      setStartingScenarioId(null);
    }
  }

  function handleLearningSearch(event) {
    event.preventDefault();
    const trimmed = learnQuery.trim();
    const target = trimmed
      ? `/learn/${activeTrack}?q=${encodeURIComponent(trimmed)}`
      : `/learn/${activeTrack}`;
    router.push(target);
  }

  return (
    <AppShell
      userEmail={userEmail}
      activeTrack={activeTrack}
      accessToken={accessToken}
      onTrackChanged={(updated) => {
        setProfile(updated);
        setCategoryFilter("ALL");
      }}
    >
      <div className="space-y-6">
        {(loadError || actionError) && (
          <div role="alert" className="rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
            {actionError || loadError}
          </div>
        )}

        {/* Single-track compact header */}
        <section className="relative overflow-hidden rounded border border-[var(--surface-border)] bg-black px-5 py-4">
          {isTechTrack && (
            <div className="pointer-events-none absolute right-2 top-1/2 h-28 w-40 -translate-y-1/2 opacity-50">
              <DarkGeoCanvas accentColor={trackMeta.accentHex} opacity={0.42} />
            </div>
          )}
          <div className="relative flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
                <span
                  aria-hidden="true"
                  className={`h-1.5 w-1.5 rounded-full ${isTechTrack ? "animate-pulse" : ""}`}
                  style={{ backgroundColor: "var(--track-accent)" }}
                />
                <span>{trackMeta.role}</span>
                <span>·</span>
                <span>{trackMeta.feelLabel}</span>
              </div>
              <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">
                {trackMeta.name} Dashboard
              </h1>
              <p className="max-w-2xl text-xs text-[var(--text-muted)]">{trackMeta.summary}</p>
            </div>
          </div>
        </section>

        {/* Sidebar + Main Screen */}
        <div className="grid gap-6 lg:grid-cols-[310px_1fr] lg:items-start">
          {/* Left Sidebar: Available Simulations + Categories + Generate New Simulation */}
          <aside
            aria-label="Available track simulations"
            className="rounded border border-[var(--surface-border)] bg-black p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-white">Simulations</h2>
              <span className="font-mono text-[11px] text-[var(--text-muted)]">
                {filteredScenarios.length} shown
              </span>
            </div>

            <button
              type="button"
              onClick={() => setStudioModalOpen(true)}
              disabled={!accessToken}
              className="mt-3 min-h-10 w-full rounded bg-white px-3 py-2 text-xs font-semibold text-black transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              + Generate New Simulation
            </button>

            <div
              role="group"
              aria-label="Filter simulations by category"
              className="mt-3 flex flex-wrap gap-1.5 border-b border-[var(--surface-border)] pb-3"
            >
              {CATEGORIES.map((cat) => {
                const selected = categoryFilter === cat.id;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    aria-pressed={selected}
                    onClick={() => setCategoryFilter(cat.id)}
                    className={`rounded border px-2 py-0.5 text-[11px] transition-colors ${
                      selected
                        ? "border-white bg-white font-medium text-black"
                        : "border-[var(--surface-border)] bg-black text-[var(--text-muted)] hover:border-white hover:text-white"
                    }`}
                  >
                    {cat.label}
                  </button>
                );
              })}
            </div>

            <div data-lenis-prevent className="mt-3 max-h-[620px] space-y-2.5 overflow-y-auto pr-1">
              {loadingTrackData ? (
                <p className="py-4 font-mono text-xs text-[var(--text-muted)]">Loading simulations...</p>
              ) : filteredScenarios.length === 0 ? (
                <p className="py-4 text-xs text-[var(--text-muted)]">
                  No simulations match this category yet. Generate one above.
                </p>
              ) : (
                filteredScenarios.map((scenario) => {
                  const activeSess = activeSessionByScenario[scenario.id];
                  const isStudio = scenario.source === "ai_generated";
                  const isStarting = startingScenarioId === scenario.id;
                  return (
                    <article
                      key={scenario.id}
                      className="rounded border border-[var(--surface-border)] bg-black p-3 transition-colors hover:border-[var(--surface-border-strong)]"
                    >
                      <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase">
                        <span className="rounded border border-[var(--surface-border)] px-1.5 py-0.5 text-white">
                          {isStudio ? "Studio" : "Curated"}
                        </span>
                        <span className="rounded border border-[var(--surface-border)] px-1.5 py-0.5 text-[var(--text-muted)]">
                          {scenario.difficulty}
                        </span>
                        {activeSess && (
                          <span
                            className="rounded border px-1.5 py-0.5 text-white"
                            style={{ borderColor: "var(--track-accent)" }}
                          >
                            In Progress
                          </span>
                        )}
                      </div>

                      <h3 className="mt-2 text-xs font-semibold text-white">{scenario.title}</h3>
                      <p className="mt-1 line-clamp-2 text-[11px] leading-4 text-[var(--text-muted)]">
                        {scenario.summary}
                      </p>

                      <div className="mt-2.5 flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px] text-[var(--text-muted)]">
                          {Math.round(scenario.sla_seconds / 60)}m · ${scenario.burn_rate_per_min}/m
                        </span>
                        <button
                          type="button"
                          onClick={() => handleStartScenario(scenario.id)}
                          disabled={isStarting || !accessToken}
                          className="min-h-8 rounded border border-white bg-black px-2.5 py-1 text-[11px] font-medium text-white transition-colors hover:bg-white hover:text-black disabled:opacity-50"
                        >
                          {isStarting ? "Opening..." : activeSess ? "Resume" : "Start"}
                        </button>
                      </div>
                    </article>
                  );
                })
              )}
            </div>
          </aside>

          {/* Main Screen: Overall Rubrics, Previous Simulations & Scores, Learning Hub Search, Suggested Resources */}
          <div className="space-y-6">
            {/* Panel 1 & Panel 2 */}
            <div className="grid gap-6 xl:grid-cols-2">
              {/* Current Overall Rubrics */}
              <section
                aria-labelledby="overall-rubrics-heading"
                className="rounded border border-[var(--surface-border)] bg-black p-5"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 id="overall-rubrics-heading" className="text-sm font-semibold text-white">
                      Current Overall Rubrics
                    </h2>
                    <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                      Weighted skill profile across your {trackMeta.shortName} evaluations.
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-mono text-lg font-semibold text-white">
                      {rubricSummary.hasScores ? `${rubricSummary.overallAvg.toFixed(1)}%` : "—"}
                    </p>
                    <p className="font-mono text-[10px] uppercase text-[var(--text-muted)]">Overall</p>
                  </div>
                </div>

                <ul className="mt-4 space-y-3">
                  {rubricSummary.rows.map((row) => (
                    <li key={row.dimension} className="space-y-1">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <span className="text-white">
                          {row.dimension}{" "}
                          <span className="font-mono text-[10px] text-[var(--text-muted)]">
                            ({row.weight}%)
                          </span>
                        </span>
                        <span className="font-mono text-xs text-white">
                          {row.hasVal ? `${row.score.toFixed(1)}%` : "0.0%"}
                        </span>
                      </div>
                      <progress
                        max={100}
                        value={row.score}
                        className="h-1.5 w-full overflow-hidden rounded accent-white"
                      />
                    </li>
                  ))}
                </ul>
              </section>

              {/* Previous Simulations & Scores */}
              <section
                aria-labelledby="previous-sims-heading"
                className="rounded border border-[var(--surface-border)] bg-black p-5"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 id="previous-sims-heading" className="text-sm font-semibold text-white">
                      Previous Simulations &amp; Scores
                    </h2>
                    <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                      Past and active runs in {trackMeta.name}.
                    </p>
                  </div>
                  <span className="font-mono text-xs text-[var(--text-muted)]">
                    {trackSessions.length} total
                  </span>
                </div>

                <div data-lenis-prevent className="mt-4 max-h-72 space-y-2.5 overflow-y-auto pr-1">
                  {loadingTrackData ? (
                    <p className="font-mono text-xs text-[var(--text-muted)]">Loading session scores...</p>
                  ) : trackSessions.length === 0 ? (
                    <p className="text-xs text-[var(--text-muted)]">
                      No {trackMeta.shortName} simulations started yet. Pick one from the sidebar to begin.
                    </p>
                  ) : (
                    trackSessions.map((sess) => {
                      const sc = scorecardMap[sess.id];
                      const scenarioTitle = scenarioById[sess.scenario_id]?.title || "Simulation Session";
                      const scoreVal = sc ? Number(sc.overall_score || 0).toFixed(1) : null;

                      return (
                        <div
                          key={sess.id}
                          className="flex flex-wrap items-center justify-between gap-3 rounded border border-[var(--surface-border)] bg-black px-3.5 py-2.5"
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span
                                aria-hidden="true"
                                className="h-1.5 w-1.5 shrink-0 rounded-full"
                                style={{
                                  backgroundColor:
                                    sess.status === "EVALUATED" ? "#34d399" : "var(--track-accent)",
                                }}
                              />
                              <p className="truncate text-xs font-medium text-white">{scenarioTitle}</p>
                            </div>
                            <p suppressHydrationWarning className="mt-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                              {sess.status}
                              {sess.started_at
                                ? ` · ${new Date(sess.started_at).toLocaleDateString()}`
                                : ""}
                            </p>
                          </div>

                          <div className="flex items-center gap-2.5">
                            {scoreVal !== null && (
                              <span className="font-mono text-xs font-semibold text-white">
                                {scoreVal}/100
                              </span>
                            )}
                            {sess.status === "EVALUATED" ? (
                              <Link
                                href={`/workspace/${sess.id}/scorecard`}
                                className="rounded border border-[var(--surface-border)] px-2.5 py-1 text-[11px] font-medium text-white hover:border-white"
                              >
                                Scorecard
                              </Link>
                            ) : (
                              <Link
                                href={`/workspace/${sess.id}`}
                                className="rounded bg-white px-2.5 py-1 text-[11px] font-medium text-black hover:opacity-90"
                              >
                                Resume
                              </Link>
                            )}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </section>
            </div>

            {/* Panel 3 & Panel 4: Learning Hub Search + Suggested Resources from Previous Simulations */}
            <div className="grid gap-6 xl:grid-cols-2">
              {/* Learning Hub Search Panel (opens dedicated /learn/[trackId] page) */}
              <section
                aria-labelledby="learning-hub-panel-heading"
                className="flex flex-col justify-between rounded border border-[var(--surface-border)] bg-black p-5"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h2 id="learning-hub-panel-heading" className="text-sm font-semibold text-white">
                      Learning Hub Search
                    </h2>
                    <span className="rounded border border-[var(--surface-border)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                      Dedicated Page
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    Search {trackMeta.shortName} guides &amp; remediation topics. Opens the Learning Hub page (automated scraping pipeline connects in F9).
                  </p>

                  <form onSubmit={handleLearningSearch} className="mt-4 flex flex-wrap gap-2">
                    <input
                      type="search"
                      aria-label="Search learning hub resources"
                      value={learnQuery}
                      onChange={(e) => setLearnQuery(e.target.value)}
                      placeholder={`Search ${trackMeta.shortName} topics, guides, or skills...`}
                      className="min-h-10 min-w-[180px] flex-1 rounded border border-[var(--surface-border)] bg-black px-3 text-xs text-white placeholder:text-[var(--text-muted)]"
                    />
                    <button
                      type="submit"
                      className="min-h-10 rounded bg-white px-4 py-2 text-xs font-medium text-black transition-opacity hover:opacity-90"
                    >
                      Search Hub →
                    </button>
                  </form>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-[var(--surface-border)] pt-3 text-xs">
                  <span className="font-mono text-[11px] text-[var(--text-muted)]">
                    {(learningHub?.resources || []).length} track resources indexed
                  </span>
                  <Link
                    href={`/learn/${activeTrack}`}
                    className="font-medium text-white hover:underline"
                  >
                    Open Full Learning Hub →
                  </Link>
                </div>
              </section>

              {/* Suggested Resources from Every Previous Simulation (opens dedicated /resources page) */}
              <section
                aria-labelledby="prev-resources-heading"
                className="flex flex-col justify-between rounded border border-[var(--surface-border)] bg-black p-5"
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <h2 id="prev-resources-heading" className="text-sm font-semibold text-white">
                      Suggested Resources (Past Simulations)
                    </h2>
                    <span className="rounded border border-[var(--surface-border)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                      Dedicated Page
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    Remediation guides recommended by your previous {trackMeta.shortName} scorecards.
                  </p>

                  {suggestedFromPrevious.length === 0 ? (
                    <p className="mt-4 text-xs text-[var(--text-muted)]">
                      Complete and evaluate a simulation to see personalized resource recommendations here.
                    </p>
                  ) : (
                    <ul className="mt-4 space-y-2">
                      {suggestedFromPrevious.slice(0, 3).map((item) => (
                        <li
                          key={item.key}
                          className="flex items-center justify-between gap-3 rounded border border-[var(--surface-border)] bg-black px-3 py-2"
                        >
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-xs font-medium text-white">{item.title}</p>
                            <p className="truncate font-mono text-[10px] text-[var(--text-muted)]">
                              From: {item.scenarioTitle} · {item.dimension}
                            </p>
                          </div>
                          {item.sourceUrl ? (
                            <a
                              href={item.sourceUrl}
                              target="_blank"
                              rel="noreferrer"
                              className="shrink-0 font-mono text-[11px] text-white underline"
                            >
                              Read ↗
                            </a>
                          ) : (
                            <Link
                              href={`/workspace/${item.sessionId}/scorecard`}
                              className="shrink-0 font-mono text-[11px] text-white underline"
                            >
                              View
                            </Link>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-[var(--surface-border)] pt-3 text-xs">
                  <span className="font-mono text-[11px] text-[var(--text-muted)]">
                    {suggestedFromPrevious.length} suggested from previous runs
                  </span>
                  <Link href="/resources" className="font-medium text-white hover:underline">
                    Open Suggested Resources Page →
                  </Link>
                </div>
              </section>
            </div>
          </div>
        </div>
      </div>

      <ScenarioStudioModal
        isOpen={studioModalOpen}
        onClose={() => setStudioModalOpen(false)}
        accessToken={accessToken}
        activeTrack={activeTrack}
        onPublished={(published) => {
          setScenarios((prev) => [published, ...prev.filter((s) => s.id !== published.id)]);
          setCategoryFilter("ALL");
        }}
      />
    </AppShell>
  );
}
