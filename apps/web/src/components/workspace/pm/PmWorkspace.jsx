"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  askSessionAssistant,
  evaluateSessionWork,
  getSessionDetail,
  recordSessionEvent,
  saveSessionDraft,
  submitSessionWork,
} from "../../../lib/api";
import { WorkspaceShell } from "../WorkspaceShell";
import { WorkspaceTaskPanel } from "../WorkspaceTaskPanel";
import { SweSlackPanel } from "../swe/SweSlackPanel";
import { PmDuckDbStudio } from "./PmDuckDbStudio";
import { PmFeatureKanban } from "./PmFeatureKanban";
import { PmPrdEditor } from "./PmPrdEditor";

function safeParseJson(raw) {
  try {
    const parsed = JSON.parse(raw || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

const PM_EVIDENCE_TABS = [
  { id: "duckdb", label: "DuckDB Analytics Studio" },
  { id: "signals", label: "Stakeholder Signals" },
  { id: "evidence", label: "Recorded Evidence" },
];

export function PmWorkspace({ accessToken, initialSession }) {
  const router = useRouter();
  const [session, setSession] = useState(initialSession);
  const [draftFiles, setDraftFiles] = useState(() => initialSession.current_state?.files || {});
  const [activeSurfaceTab, setActiveSurfaceTab] = useState("prd");
  const [activeEvidenceTab, setActiveEvidenceTab] = useState("duckdb");
  const [showRawJson, setShowRawJson] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isSendingMessage, setIsSendingMessage] = useState(false);
  const [isAskingAssistant, setIsAskingAssistant] = useState(false);
  const [statusBanner, setStatusBanner] = useState("");
  const [errorBanner, setErrorBanner] = useState("");

  const isReadOnly = session.status !== "ACTIVE";
  const codebase = session.scenario?.initial_codebase || {};
  const analyticsTables = codebase.analytics_tables || {};
  const presetQueries = codebase.preset_queries || [];
  const roadmapBacklog = codebase.roadmap_backlog || [];
  const logs = Array.isArray(session.scenario?.initial_logs) ? session.scenario.initial_logs : [];
  const messages = Array.isArray(session.current_state?.messages) ? session.current_state.messages : [];
  const events = Array.isArray(session.current_state?.events) ? session.current_state.events : [];
  const channelName = codebase.task?.channel || "#pm-growth-warroom";

  const activeFiles =
    isReadOnly && session.current_state?.submitted_files
      ? session.current_state.submitted_files
      : draftFiles;
  const prdDoc = safeParseJson(activeFiles?.["prd_document.json"]);
  const roadmapPlan = safeParseJson(activeFiles?.["roadmap_plan.json"]);

  function handleChangeFileContent(path, content) {
    setDraftFiles((prev) => ({ ...prev, [path]: content }));
    setIsDirty(true);
  }

  function updatePrdField(field, value) {
    if (isReadOnly) return;
    const next = { ...prdDoc, [field]: value };
    handleChangeFileContent("prd_document.json", JSON.stringify(next, null, 2) + "\n");
  }

  function updateRoadmapField(field, value) {
    if (isReadOnly) return;
    const next = { ...roadmapPlan, [field]: value };
    handleChangeFileContent("roadmap_plan.json", JSON.stringify(next, null, 2) + "\n");
  }

  async function handleSaveDraft() {
    if (isSaving || isReadOnly) return;
    setIsSaving(true);
    setErrorBanner("");
    setStatusBanner("");
    try {
      const updated = await saveSessionDraft(accessToken, session.id, {
        files: draftFiles,
        activeFile: activeSurfaceTab === "kanban" ? "roadmap_plan.json" : "prd_document.json",
      });
      setSession(updated);
      setIsDirty(false);
      setStatusBanner("PM PRD and roadmap configuration draft saved.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to save PM draft.");
    } finally {
      setIsSaving(false);
    }
  }

  async function handleRefreshSession() {
    if (isRefreshing) return;
    setIsRefreshing(true);
    setErrorBanner("");
    try {
      const latest = await getSessionDetail(accessToken, session.id);
      setSession(latest);
      if (!isDirty && latest.current_state?.files) {
        setDraftFiles(latest.current_state.files);
      }
      setStatusBanner("Synced SLA and timeline with server.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to sync session.");
    } finally {
      setIsRefreshing(false);
    }
  }

  async function handleInspectSurface(surface, detail) {
    if (isReadOnly) return;
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "artifact_inspected",
        payload: { surface, detail },
      });
      setSession(updated);
      setStatusBanner(`Recorded PM inspection: ${surface} (${detail}).`);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to record inspection evidence.");
    }
  }

  async function handleInspectSignals() {
    if (isReadOnly) return;
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "log_inspected",
        payload: { filter: "pm_stakeholder_signals" },
      });
      setSession(updated);
      setStatusBanner("Recorded inspection of stakeholder & analytics alerts.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to record signal inspection.");
    }
  }

  async function handleSendMessage(text) {
    if (isSendingMessage || isReadOnly) return;
    setIsSendingMessage(true);
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "slack_message",
        payload: { text },
      });
      setSession(updated);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to post message.");
    } finally {
      setIsSendingMessage(false);
    }
  }

  async function handleAskAssistant(text) {
    if (isAskingAssistant || isReadOnly) return;
    setIsAskingAssistant(true);
    setErrorBanner("");
    setStatusBanner("");
    try {
      if (isDirty) {
        await saveSessionDraft(accessToken, session.id, {
          files: draftFiles,
          activeFile: activeSurfaceTab === "kanban" ? "roadmap_plan.json" : "prd_document.json",
        });
        setIsDirty(false);
      }
      const updated = await askSessionAssistant(accessToken, session.id, text);
      setSession(updated);
      setStatusBanner(`Principal PM AI colleague replied in ${channelName} (advisory only).`);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to reach AI colleague.");
    } finally {
      setIsAskingAssistant(false);
    }
  }

  async function handleSubmitWork() {
    if (isSubmitting || isReadOnly) return;
    setIsSubmitting(true);
    setErrorBanner("");
    setStatusBanner("");
    try {
      const submitted = await submitSessionWork(accessToken, session.id, draftFiles);
      setSession(submitted);
      setIsDirty(false);
      setStatusBanner(
        "PM PRD and roadmap artifacts submitted. Click 'Run Verification & Scorecard' to evaluate.",
      );
    } catch (err) {
      setErrorBanner(err?.message || "Failed to submit PM work.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleEvaluateWork() {
    if (isEvaluating || session.status !== "SUBMITTED") return;
    setIsEvaluating(true);
    setErrorBanner("");
    setStatusBanner("Evaluating PRD quality, RICE prioritization, SQL evidence, and metrics...");
    try {
      await evaluateSessionWork(accessToken, session.id);
      router.push(`/workspace/${session.id}/scorecard`);
      router.refresh();
    } catch (err) {
      setStatusBanner("");
      setErrorBanner(err?.message || "PM scorecard evaluation could not complete.");
    } finally {
      setIsEvaluating(false);
    }
  }

  return (
    <WorkspaceShell
      statusBanner={statusBanner}
      errorBanner={errorBanner}
      taskPanel={
        <WorkspaceTaskPanel
          session={session}
          onRefreshSession={handleRefreshSession}
          onSubmitWork={handleSubmitWork}
          onEvaluateWork={handleEvaluateWork}
          isRefreshing={isRefreshing}
          isSubmitting={isSubmitting}
          isEvaluating={isEvaluating}
          hasUnsavedDraft={isDirty}
        />
      }
      workSurface={
        <div className="space-y-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] pb-3">
            <div>
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                PRD &amp; Roadmap Prioritization Studio
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Author user stories &amp; success criteria and prioritize features on the RICE Kanban.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div role="tablist" aria-label="PM primary work tools" className="flex gap-1">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeSurfaceTab === "prd"}
                  onClick={() => {
                    setActiveSurfaceTab("prd");
                    setShowRawJson(false);
                  }}
                  className={`min-h-8 rounded border px-2.5 py-1 text-xs font-medium ${
                    activeSurfaceTab === "prd" && !showRawJson
                      ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                      : "border-[var(--surface-border)] text-[var(--text-muted)]"
                  }`}
                >
                  PRD Editor
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeSurfaceTab === "kanban"}
                  onClick={() => {
                    setActiveSurfaceTab("kanban");
                    setShowRawJson(false);
                  }}
                  className={`min-h-8 rounded border px-2.5 py-1 text-xs font-medium ${
                    activeSurfaceTab === "kanban" && !showRawJson
                      ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                      : "border-[var(--surface-border)] text-[var(--text-muted)]"
                  }`}
                >
                  Feature Kanban
                </button>
              </div>

              <button
                type="button"
                onClick={() => setShowRawJson((prev) => !prev)}
                className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
              >
                {showRawJson ? "Structured View" : "Inspect Raw JSON"}
              </button>

              {!isReadOnly && (
                <button
                  type="button"
                  onClick={handleSaveDraft}
                  disabled={isSaving || !isDirty}
                  className="min-h-8 rounded bg-[var(--track-accent)] px-3 py-1 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
                >
                  {isSaving ? "Saving..." : isDirty ? "Save Draft" : "Draft Saved"}
                </button>
              )}
            </div>
          </div>

          {showRawJson ? (
            <div className="grid gap-3 md:grid-cols-2">
              {["prd_document.json", "roadmap_plan.json"].map((filePath) => (
                <div key={filePath} className="space-y-1">
                  <label htmlFor={`raw-${filePath}`} className="block font-mono text-xs font-semibold">
                    {filePath}
                  </label>
                  <textarea
                    id={`raw-${filePath}`}
                    rows={12}
                    disabled={isReadOnly}
                    value={activeFiles?.[filePath] || ""}
                    onChange={(e) => handleChangeFileContent(filePath, e.target.value)}
                    className="w-full rounded border border-zinc-300 bg-white p-2 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
                  />
                </div>
              ))}
            </div>
          ) : activeSurfaceTab === "kanban" ? (
            <PmFeatureKanban
              backlog={roadmapBacklog}
              roadmapPlan={roadmapPlan}
              onUpdateField={updateRoadmapField}
              onInspectKanban={() => handleInspectSurface("feature_kanban", "rice_kanban")}
              isReadOnly={isReadOnly}
            />
          ) : (
            <PmPrdEditor
              prdDoc={prdDoc}
              onUpdateField={updatePrdField}
              onInspectPrd={() => handleInspectSurface("prd_editor", "prd_document.json")}
              isReadOnly={isReadOnly}
            />
          )}
        </div>
      }
      evidencePanel={
        <div className="overflow-hidden rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)]">
          <div
            role="tablist"
            aria-label="PM analytics and stakeholder signals"
            className="flex flex-nowrap overflow-x-auto border-b border-[var(--surface-border)] px-3"
          >
            {PM_EVIDENCE_TABS.map((tab) => {
              const selected = activeEvidenceTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  id={`pm-tab-${tab.id}`}
                  aria-selected={selected}
                  onClick={() => setActiveEvidenceTab(tab.id)}
                  className="relative shrink-0 whitespace-nowrap px-3 py-2 text-xs font-medium text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[selected=true]:border-b-2 aria-[selected=true]:border-[var(--track-accent)] aria-[selected=true]:text-[var(--text-primary)]"
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div
            role="tabpanel"
            aria-labelledby={`pm-tab-${activeEvidenceTab}`}
            className="p-4 text-xs"
          >
            {activeEvidenceTab === "duckdb" && (
              <PmDuckDbStudio
                analyticsTables={analyticsTables}
                presetQueries={presetQueries}
                onRecordSqlEvidence={(detail) => handleInspectSurface("duckdb_studio", detail)}
                isReadOnly={isReadOnly}
              />
            )}

            {activeEvidenceTab === "signals" && (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[var(--text-muted)]">
                    Support escalations, analytics alerts, and Enterprise Sales requirements.
                  </p>
                  <button
                    type="button"
                    onClick={handleInspectSignals}
                    disabled={isReadOnly}
                    className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
                  >
                    Record Signal Inspection
                  </button>
                </div>
                <ul className="space-y-2">
                  {logs.map((entry) => (
                    <li
                      key={entry.id}
                      className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] p-2.5 font-mono text-[11px]"
                    >
                      <span className="font-semibold">[{entry.level}]</span>{" "}
                      <span className="text-[var(--text-muted)]">{entry.service}:</span>{" "}
                      {entry.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {activeEvidenceTab === "evidence" && (
              <ul className="max-h-60 space-y-2 overflow-y-auto">
                {events.map((evt) => (
                  <li
                    key={evt.id}
                    className="rounded border border-[var(--surface-border)] bg-[var(--surface-bg)] px-2.5 py-1.5 text-[11px]"
                  >
                    <span className="font-mono font-semibold text-[var(--text-primary)]">
                      {evt.type}
                    </span>{" "}
                    <span className="text-[var(--text-muted)]">
                      · {evt.timestamp ? new Date(evt.timestamp).toLocaleTimeString() : ""}
                    </span>
                    {evt.payload && Object.keys(evt.payload).length > 0 && (
                      <span className="ml-2 font-mono text-[var(--text-muted)]">
                        {JSON.stringify(evt.payload)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      }
      communicationPanel={
        <SweSlackPanel
          channelName={channelName}
          messages={messages}
          onSendMessage={handleSendMessage}
          onAskAssistant={handleAskAssistant}
          isSending={isSendingMessage}
          isAskingAssistant={isAskingAssistant}
          isReadOnly={isReadOnly}
        />
      }
    />
  );
}
