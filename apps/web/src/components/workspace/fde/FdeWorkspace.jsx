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
import { SweCodeEditor } from "../swe/SweCodeEditor";
import { SweEvidenceTabs } from "../swe/SweEvidenceTabs";
import { SweSlackPanel } from "../swe/SweSlackPanel";
import { FdeClientBriefPanel } from "./FdeClientBriefPanel";

function safeParseJson(raw) {
  try {
    const parsed = JSON.parse(raw || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function FdeWorkspace({ accessToken, initialSession }) {
  const router = useRouter();
  const [session, setSession] = useState(initialSession);
  const [draftFiles, setDraftFiles] = useState(() => initialSession.current_state?.files || {});
  const [activeFile, setActiveFile] = useState(() => {
    const initialFiles = initialSession.current_state?.files || {};
    return initialFiles["src/webhook_adapter.py"] ? "src/webhook_adapter.py" : Object.keys(initialFiles)[0] || "";
  });
  const [surfaceTab, setSurfaceTab] = useState("code");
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
  const fileMetaMap = codebase.files || {};
  const clientBrief = codebase.client_brief || {};
  const logs = Array.isArray(session.scenario?.initial_logs) ? session.scenario.initial_logs : [];
  const messages = Array.isArray(session.current_state?.messages) ? session.current_state.messages : [];
  const terminalHistory = Array.isArray(session.current_state?.terminal_history)
    ? session.current_state.terminal_history
    : [];
  const events = Array.isArray(session.current_state?.events) ? session.current_state.events : [];
  const channelName = codebase.task?.channel || "#fde-meridian-bank";

  const activeFiles =
    isReadOnly && session.current_state?.submitted_files
      ? session.current_state.submitted_files
      : draftFiles;
  const proposal = safeParseJson(activeFiles?.["client_proposal.json"]);

  function handleChangeFileContent(path, content) {
    setDraftFiles((prev) => ({ ...prev, [path]: content }));
    setIsDirty(true);
  }

  function updateProposalField(field, value) {
    if (isReadOnly) return;
    const next = { ...proposal, [field]: value };
    handleChangeFileContent("client_proposal.json", JSON.stringify(next, null, 2) + "\n");
  }

  async function handleSaveDraft() {
    if (isSaving || isReadOnly) return;
    setIsSaving(true);
    setErrorBanner("");
    setStatusBanner("");
    try {
      const updated = await saveSessionDraft(accessToken, session.id, {
        files: draftFiles,
        activeFile,
      });
      setSession(updated);
      setIsDirty(false);
      setStatusBanner("FDE adapter code and client proposal draft saved.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to save FDE draft.");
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
      setStatusBanner("Synced SLA and client cutover timeline with server.");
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
      if (isDirty) {
        await saveSessionDraft(accessToken, session.id, { files: draftFiles, activeFile });
        setIsDirty(false);
      }
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "terminal_command",
        payload: { command },
      });
      setSession(updated);
    } catch (err) {
      setErrorBanner(err?.message || "Failed to run simulated terminal command.");
    } finally {
      setIsRunningCommand(false);
    }
  }

  async function handleInspectBrief() {
    if (isReadOnly) return;
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "artifact_inspected",
        payload: { surface: "client_brief", detail: clientBrief?.client_name || "client_brief" },
      });
      setSession(updated);
      setStatusBanner("Recorded Client Briefing review.");
    } catch (err) {
      setErrorBanner(err?.message || "Failed to record Client Brief review.");
    }
  }

  async function handleLogFilterInspected(filterText) {
    if (isReadOnly) return;
    setErrorBanner("");
    try {
      const updated = await recordSessionEvent(accessToken, session.id, {
        type: "log_inspected",
        payload: { filter: filterText },
      });
      setSession(updated);
      setStatusBanner(`Recorded log inspection (${filterText}).`);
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
        await saveSessionDraft(accessToken, session.id, { files: draftFiles, activeFile });
        setIsDirty(false);
      }
      const updated = await askSessionAssistant(accessToken, session.id, text);
      setSession(updated);
      setStatusBanner(`FDE Staff colleague replied in ${channelName} (advisory only).`);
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
        "FDE adapter code and client architecture proposal submitted. Click 'Run Verification & Scorecard' to run isolated sandbox checks.",
      );
    } catch (err) {
      setErrorBanner(err?.message || "Failed to submit FDE work.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleEvaluateWork() {
    if (isEvaluating || session.status !== "SUBMITTED") return;
    setIsEvaluating(true);
    setErrorBanner("");
    setStatusBanner("Running isolated sandbox contract tests and FDE scorecard evaluation...");
    try {
      await evaluateSessionWork(accessToken, session.id);
      router.push(`/workspace/${session.id}/scorecard`);
      router.refresh();
    } catch (err) {
      setStatusBanner("");
      setErrorBanner(err?.message || "FDE verification and scorecard could not complete.");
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
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-2.5">
            <div role="tablist" aria-label="FDE primary workbench" className="flex gap-1.5">
              <button
                type="button"
                role="tab"
                aria-selected={surfaceTab === "code"}
                onClick={() => setSurfaceTab("code")}
                className={`min-h-8 rounded border px-3 py-1 text-xs font-medium ${
                  surfaceTab === "code"
                    ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--surface-border)] text-[var(--text-muted)]"
                }`}
              >
                Hybrid Monaco Codebase
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={surfaceTab === "brief"}
                onClick={() => setSurfaceTab("brief")}
                className={`min-h-8 rounded border px-3 py-1 text-xs font-medium ${
                  surfaceTab === "brief"
                    ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)] text-[var(--text-primary)]"
                    : "border-[var(--surface-border)] text-[var(--text-muted)]"
                }`}
              >
                Client Briefing &amp; Proposal
              </button>
            </div>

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

          {surfaceTab === "brief" ? (
            <div className="rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
              <FdeClientBriefPanel
                clientBrief={clientBrief}
                proposal={proposal}
                onUpdateProposal={updateProposalField}
                onInspectBrief={handleInspectBrief}
                isReadOnly={isReadOnly}
              />
            </div>
          ) : (
            <SweCodeEditor
              files={activeFiles}
              fileMetaMap={fileMetaMap}
              activeFile={activeFile}
              onSelectFile={setActiveFile}
              onChangeFileContent={handleChangeFileContent}
              onSaveDraft={handleSaveDraft}
              isSaving={isSaving}
              isDirty={isDirty}
              isReadOnly={isReadOnly}
              submittedFiles={session.current_state?.submitted_files}
            />
          )}
        </div>
      }
      evidencePanel={
        <SweEvidenceTabs
          logs={logs}
          terminalHistory={terminalHistory}
          events={events}
          onRunCommand={handleRunCommand}
          onLogFilterInspected={handleLogFilterInspected}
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
