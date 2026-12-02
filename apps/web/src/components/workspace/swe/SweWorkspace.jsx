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
import { SweCodeEditor } from "./SweCodeEditor";
import { SweEvidenceTabs } from "./SweEvidenceTabs";
import { SweSlackPanel } from "./SweSlackPanel";

export function SweWorkspace({ accessToken, initialSession }) {
  const router = useRouter();
  const [session, setSession] = useState(initialSession);
  const [draftFiles, setDraftFiles] = useState(() => initialSession.current_state?.files || {});
  const [activeFile, setActiveFile] = useState(() => {
    const initialFiles = initialSession.current_state?.files || {};
    return initialSession.current_state?.active_file || Object.keys(initialFiles)[0] || "";
  });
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
  const fileMetaMap = session.scenario?.initial_codebase?.files || {};
  const logs = Array.isArray(session.scenario?.initial_logs) ? session.scenario.initial_logs : [];
  const messages = Array.isArray(session.current_state?.messages) ? session.current_state.messages : [];
  const terminalHistory = Array.isArray(session.current_state?.terminal_history)
    ? session.current_state.terminal_history
    : [];
  const events = Array.isArray(session.current_state?.events) ? session.current_state.events : [];
  const channelName = session.scenario?.initial_codebase?.task?.channel || "#incident-checkout";

  function handleChangeFileContent(path, content) {
    setDraftFiles((prev) => ({ ...prev, [path]: content }));
    setIsDirty(true);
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
      setStatusBanner("Workspace draft saved.");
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
      setStatusBanner("Synced SLA and timeline with server.");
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
      setErrorBanner(err?.message || "Failed to run simulated command.");
    } finally {
      setIsRunningCommand(false);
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
      setStatusBanner("Log inspection recorded in session evidence.");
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
      setErrorBanner(err?.message || "Failed to send message.");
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
      setStatusBanner("AI colleague replied in #incident-checkout (advisory only).");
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
        "Work submitted. Click 'Run Verification & Scorecard' to execute authoritative sandbox tests.",
      );
    } catch (err) {
      setErrorBanner(err?.message || "Failed to submit simulation work.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleEvaluateWork() {
    if (isEvaluating || session.status !== "SUBMITTED") return;
    setIsEvaluating(true);
    setErrorBanner("");
    setStatusBanner("Executing authoritative verification in an isolated sandbox...");
    try {
      await evaluateSessionWork(accessToken, session.id);
      router.push(`/workspace/${session.id}/scorecard`);
      router.refresh();
    } catch (err) {
      setStatusBanner("");
      setErrorBanner(err?.message || "Sandbox verification could not complete.");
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
        <SweCodeEditor
          fileMetaMap={fileMetaMap}
          files={draftFiles}
          activeFile={activeFile}
          onSelectFile={setActiveFile}
          onChangeFileContent={handleChangeFileContent}
          onSaveDraft={handleSaveDraft}
          isSaving={isSaving}
          isDirty={isDirty}
          isReadOnly={isReadOnly}
          submittedFiles={session.current_state?.submitted_files}
        />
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
