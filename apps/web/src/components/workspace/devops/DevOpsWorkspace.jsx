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
import { DevOpsDashboardPanels } from "./DevOpsDashboardPanels";
import { DevOpsRemediationForm } from "./DevOpsRemediationForm";

function safeParseJson(raw) {
  try {
    const parsed = JSON.parse(raw || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function DevOpsWorkspace({ accessToken, initialSession }) {
  const router = useRouter();
  const [session, setSession] = useState(initialSession);
  const [draftFiles, setDraftFiles] = useState(() => initialSession.current_state?.files || {});
  const [activeMode, setActiveMode] = useState("remediation");
  const [showRawJson, setShowRawJson] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isRunningCommand, setIsRunningCommand] = useState(false);
  const [isSendingMessage, setIsSendingMessage] = useState(false);
  const [isAskingAssistant, setIsAskingAssistant] = useState(false);
  const [statusBanner, setStatusBanner] = useState("");
  const [errorBanner, setErrorBanner] = useState("");

  const isReadOnly = session.status !== "ACTIVE";
  const codebase = session.scenario?.initial_codebase || {};
  const logs = Array.isArray(session.scenario?.initial_logs) ? session.scenario.initial_logs : [];
  const messages = Array.isArray(session.current_state?.messages) ? session.current_state.messages : [];
  const terminalHistory = Array.isArray(session.current_state?.terminal_history)
    ? session.current_state.terminal_history
    : [];
  const events = Array.isArray(session.current_state?.events) ? session.current_state.events : [];
  const channelName = codebase.task?.channel || "#sre-prod-sev1";

  const activeFiles =
    isReadOnly && session.current_state?.submitted_files
      ? session.current_state.submitted_files
      : draftFiles;
  const remediation = safeParseJson(activeFiles?.["remediation_plan.json"]);
  const postmortem = safeParseJson(activeFiles?.["postmortem.json"]);

  function handleChangeFileContent(path, content) {
    setDraftFiles((prev) => ({ ...prev, [path]: content }));
    setIsDirty(true);
  }

  function updateRemediationField(field, value) {
    if (isReadOnly) return;
    const next = { ...remediation, [field]: value };
    handleChangeFileContent("remediation_plan.json", JSON.stringify(next, null, 2) + "\n");
  }

  function updatePostmortemField(field, value) {
    if (isReadOnly) return;
    const next = { ...postmortem, [field]: value };
    handleChangeFileContent("postmortem.json", JSON.stringify(next, null, 2) + "\n");
  }

  async function handleSaveDraft() {
    if (isSaving || isReadOnly) return;
    setIsSaving(true);
    setErrorBanner("");
    setStatusBanner("");
    try {
      const updated = await saveSessionDraft(accessToken, session.id, {
        files: draftFiles,
        activeFile: activeMode === "postmortem" ? "postmortem.json" : "remediation_plan.json",
      });
      setSession(updated);
      setIsDirty(false);
      setStatusBanner("SRE remediation & post-mortem draft saved.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to save draft.");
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
      setStatusBanner("Synced SLA and SEV-1 timeline with server.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to sync session.");
    } finally {
      setIsRefreshing(false);
    }
  }

  async function handleRunCommand(command) {
    if (isRunningCommand || isReadOnly) return;
    setIsRunningCommand(true);
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "terminal_command",
        payload: { command },
      });
      setSession(updated);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to run simulated CLI command.");
    } finally {
      setIsRunningCommand(false);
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
      setStatusBanner(`Recorded SRE inspection: ${surface} (${detail}).`);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to record inspection.");
    }
  }

  async function handleInspectLogs() {
    if (isReadOnly) return;
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "log_inspected",
        payload: { filter: "sre_logs" },
      });
      setSession(updated);
      setStatusBanner("Recorded SRE log inspection.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to record log inspection.");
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
          activeFile: "remediation_plan.json",
        });
        setIsDirty(false);
      }
      const updated = await askSessionAssistant(accessToken, session.id, text);
      setSession(updated);
      setStatusBanner(`Principal SRE AI colleague replied in ${channelName} (advisory only).`);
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
        "DevOps remediation & post-mortem submitted. Click 'Run Verification & Scorecard' to evaluate.",
      );
    } catch (err) {
      setErrorBanner(err?.message || "Failed to submit DevOps work.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleEvaluateWork() {
    if (isEvaluating || session.status !== "SUBMITTED") return;
    setIsEvaluating(true);
    setErrorBanner("");
    setStatusBanner("Evaluating SRE remediation, PromQL alerting, and blameless post-mortem...");
    try {
      await evaluateSessionWork(accessToken, session.id);
      router.push(`/workspace/${session.id}/scorecard`);
      router.refresh();
    } catch (err) {
      setStatusBanner("");
      setErrorBanner(err?.message || "DevOps scorecard evaluation could not complete.");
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
                SRE Incident Remediation &amp; Post-Mortem
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Mitigate OOMKills &amp; Terraform locks in the simulated environment and document preventative follow-ups.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div role="tablist" aria-label="DevOps authoring tabs" className="flex gap-1">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeMode === "remediation" && !showRawJson}
                  onClick={() => {
                    setActiveMode("remediation");
                    setShowRawJson(false);
                  }}
                  className={`min-h-8 rounded border px-2.5 py-1 text-xs font-medium ${
                    activeMode === "remediation" && !showRawJson
                      ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                      : "border-[var(--surface-border)] text-[var(--text-muted)]"
                  }`}
                >
                  Remediation Plan
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeMode === "postmortem" && !showRawJson}
                  onClick={() => {
                    setActiveMode("postmortem");
                    setShowRawJson(false);
                  }}
                  className={`min-h-8 rounded border px-2.5 py-1 text-xs font-medium ${
                    activeMode === "postmortem" && !showRawJson
                      ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                      : "border-[var(--surface-border)] text-[var(--text-muted)]"
                  }`}
                >
                  Blameless Post-Mortem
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
              {["remediation_plan.json", "postmortem.json"].map((filePath) => (
                <div key={filePath} className="space-y-1">
                  <label htmlFor={`raw-${filePath}`} className="block font-mono text-xs font-semibold">
                    {filePath}
                  </label>
                  <textarea
                    id={`raw-${filePath}`}
                    rows={11}
                    disabled={isReadOnly}
                    value={activeFiles?.[filePath] || ""}
                    onChange={(e) => handleChangeFileContent(filePath, e.target.value)}
                    className="w-full rounded border border-zinc-300 bg-white p-2 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
                  />
                </div>
              ))}
            </div>
          ) : (
            <DevOpsRemediationForm
              mode={activeMode}
              remediation={remediation}
              postmortem={postmortem}
              onUpdateRemediation={updateRemediationField}
              onUpdatePostmortem={updatePostmortemField}
              isReadOnly={isReadOnly}
            />
          )}
        </div>
      }
      evidencePanel={
        <DevOpsDashboardPanels
          grafanaMetrics={codebase.grafana_metrics}
          topology={codebase.topology}
          runbooks={codebase.runbooks}
          terminalHistory={terminalHistory}
          logs={logs}
          events={events}
          onInspectSurface={handleInspectSurface}
          onRunCommand={handleRunCommand}
          onInspectLogs={handleInspectLogs}
          isRunningCommand={isRunningCommand}
          isReadOnly={isReadOnly}
        />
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
