"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import {
  generateStudioScenario,
  publishStudioScenario,
  startOrResumeSession,
} from "../lib/api";
import { getTrackById } from "../lib/tracks";

export const STUDIO_TOPIC_OPTIONS = {
  swe: ["authentication", "rate limiting", "services", "idempotency"],
  ml: ["feature calibration drift", "ranking latency", "threshold tuning"],
  pm: ["onboarding activation drop", "checkout funnel", "enterprise permissions"],
  sales: ["SOC2 security objection", "margin-safe discount", "multi-year renewal"],
  devops: ["pod OOMKill recovery", "Terraform lock outage", "database pool saturation"],
  fde: ["HMAC rotation adapter", "legacy payload normalization", "bank webhook cutover"],
};

export const STUDIO_STACK_OPTIONS = {
  swe: [
    "Python 3.13 (Backend Services)",
    "Python 3.13 (Auth & HMAC Security)",
    "Python 3.13 (Rate Limiting & Workers)",
  ],
  ml: [
    "Python, XGBoost, Feature Store",
    "Python, scikit-learn, Drift Monitor",
    "PyTorch, Feast, Canary Rollout",
  ],
  pm: [
    "SQL, DuckDB Analytics, B2B SaaS",
    "Product Analytics, RICE Kanban, PRDs",
  ],
  sales: [
    "B2B SaaS CPQ, MEDDIC CRM, InfoSec Review",
    "Enterprise Renewal, CPQ Margin Guardrails",
  ],
  devops: [
    "Kubernetes, Terraform, Prometheus",
    "Kubernetes, Grafana PromQL, Runbooks",
    "Docker, CI Rollback, Incident Postmortem",
  ],
  fde: [
    "Python 3.13, Webhooks, HMAC-SHA256",
    "Python 3.13, Legacy API Adapter",
  ],
};

export function ScenarioStudioModal({
  isOpen,
  onClose,
  accessToken,
  activeTrack,
  onPublished,
}) {
  const router = useRouter();
  const dialogRef = useRef(null);
  const titleId = useId();

  const [difficulty, setDifficulty] = useState("intermediate");
  const [techStack, setTechStack] = useState("");
  const [topic, setTopic] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [draftResult, setDraftResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  const track = getTrackById(activeTrack);
  const stackOptions = STUDIO_STACK_OPTIONS[activeTrack] || STUDIO_STACK_OPTIONS.swe;
  const topicOptions = STUDIO_TOPIC_OPTIONS[activeTrack] || STUDIO_TOPIC_OPTIONS.swe;
  const safeTechStack = stackOptions.includes(techStack) ? techStack : "";
  const safeTopic = topicOptions.includes(topic) ? topic : "";

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return undefined;

    function handleClose() {
      dialog.returnValue = "";
      onClose?.();
    }

    // Fallback light-dismiss for browsers without native closedby="any"
    function handlePointerFallback(event) {
      if ("closedBy" in HTMLDialogElement.prototype) return;
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        event.clientX >= rect.left &&
        event.clientX <= rect.right &&
        event.clientY >= rect.top &&
        event.clientY <= rect.bottom;
      if (!inside) {
        dialog.close();
      }
    }

    dialog.addEventListener("close", handleClose);
    dialog.addEventListener("click", handlePointerFallback);
    return () => {
      dialog.removeEventListener("close", handleClose);
      dialog.removeEventListener("click", handlePointerFallback);
    };
  }, [onClose]);

  async function handleGenerate(event) {
    event.preventDefault();
    if (!accessToken || isGenerating || isPublishing) return;
    setIsGenerating(true);
    setErrorMsg("");
    setDraftResult(null);

    try {
      const created = await generateStudioScenario(accessToken, {
        track: activeTrack,
        difficulty,
        techStack: safeTechStack,
        topic: safeTopic,
      });
      setDraftResult(created);
      if (created.status !== "READY") {
        setErrorMsg(
          `Mandatory audit rejected this draft: ${created.audit_report?.reason || "Audit checks did not pass."}`,
        );
      }
    } catch (err) {
      setErrorMsg(err?.message || "Failed to generate and audit simulation.");
    } finally {
      setIsGenerating(false);
    }
  }

  async function handlePublishOnly() {
    if (!accessToken || !draftResult || draftResult.status !== "READY" || isPublishing) return;
    setIsPublishing(true);
    setErrorMsg("");
    try {
      const published = await publishStudioScenario(accessToken, draftResult.id);
      setDraftResult(null);
      onPublished?.(published);
      dialogRef.current?.close();
    } catch (err) {
      setErrorMsg(err?.message || "Failed to publish simulation.");
    } finally {
      setIsPublishing(false);
    }
  }

  async function handlePublishAndEnter() {
    if (!accessToken || !draftResult || draftResult.status !== "READY" || isPublishing) return;
    setIsPublishing(true);
    setErrorMsg("");
    try {
      const published = await publishStudioScenario(accessToken, draftResult.id);
      onPublished?.(published);
      const session = await startOrResumeSession(accessToken, published.id);
      dialogRef.current?.close();
      router.push(`/workspace/${session.id}`);
    } catch (err) {
      setErrorMsg(err?.message || "Failed to publish and launch simulation.");
      setIsPublishing(false);
    }
  }

  const canPublish =
    draftResult?.status === "READY" && Boolean(draftResult?.audit_report?.passed);

  return (
    <dialog
      ref={dialogRef}
      closedby="any"
      aria-labelledby={titleId}
      data-lenis-prevent
      className="m-auto w-[min(92vw,40rem)] rounded border border-[var(--surface-border-strong)] bg-black p-6 text-white shadow-2xl"
    >
      <div className="flex items-start justify-between gap-4 border-b border-[var(--surface-border)] pb-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
            Scenario Studio · {track ? track.name : activeTrack}
          </p>
          <h1 id={titleId} className="mt-1 text-lg font-semibold text-white">
            Generate New Simulation
          </h1>
        </div>
        <button
          type="button"
          aria-label="Close modal"
          onClick={() => dialogRef.current?.close()}
          disabled={isGenerating || isPublishing}
          className="inline-flex min-h-8 min-w-8 items-center justify-center rounded border border-[var(--surface-border)] bg-black text-xs text-white hover:border-white disabled:opacity-50"
        >
          ✕
        </button>
      </div>

      <form onSubmit={handleGenerate} className="mt-5 space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-white">Difficulty</span>
            <select
              autoFocus
              aria-label="Difficulty level"
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
              disabled={isGenerating || isPublishing}
              className="min-h-10 w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-2 text-xs text-white"
            >
              <option value="beginner">Beginner (20m SLA)</option>
              <option value="intermediate">Intermediate (30m SLA)</option>
              <option value="advanced">Advanced (40m SLA)</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-white">Tech Stack (optional)</span>
            <select
              aria-label="Tech stack"
              value={safeTechStack}
              onChange={(e) => setTechStack(e.target.value)}
              disabled={isGenerating || isPublishing}
              className="min-h-10 w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-2 text-xs text-white"
            >
              <option value="">Auto ({stackOptions[0]})</option>
              {stackOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-white">Topic (optional)</span>
            <select
              aria-label="Topic to practice"
              value={safeTopic}
              onChange={(e) => setTopic(e.target.value)}
              disabled={isGenerating || isPublishing}
              className="min-h-10 w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-2 text-xs text-white"
            >
              <option value="">Auto (by difficulty)</option>
              {topicOptions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="text-[var(--text-muted)]">Quick topics:</span>
            {topicOptions.map((item) => (
              <button
                key={item}
                type="button"
                disabled={isGenerating || isPublishing}
                onClick={() => setTopic(item)}
                className={`rounded border px-2 py-0.5 transition-colors ${
                  safeTopic === item
                    ? "border-white bg-white font-medium text-black"
                    : "border-[var(--surface-border)] bg-black text-white hover:border-white"
                }`}
              >
                {item}
              </button>
            ))}
          </div>

          <button
            type="submit"
            disabled={!accessToken || isGenerating || isPublishing}
            className="min-h-9 rounded bg-white px-4 py-1.5 text-xs font-medium text-black transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {isGenerating ? "Generating & Auditing..." : "Generate & Audit"}
          </button>
        </div>
      </form>

      {errorMsg && (
        <p role="alert" className="mt-4 rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
          {errorMsg}
        </p>
      )}

      {draftResult && (
        <div className="mt-5 rounded border border-[var(--surface-border)] bg-black p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[11px] uppercase text-white">
              {draftResult.status} · {draftResult.difficulty}
            </span>
            <span className="font-mono text-[11px] text-[var(--text-muted)]">
              {draftResult.tech_stack || "Default stack"}
              {draftResult.topic ? ` · ${draftResult.topic}` : ""}
            </span>
          </div>

          <h2 className="mt-2 text-sm font-semibold text-white">{draftResult.title}</h2>
          <p className="mt-1 text-xs leading-5 text-[var(--text-muted)]">{draftResult.summary}</p>

          <div className="mt-3 flex flex-wrap gap-2 font-mono text-[11px]">
            <span
              className={`rounded border px-2 py-0.5 ${
                draftResult.audit_report?.structural_passed
                  ? "border-emerald-400/50 text-emerald-400"
                  : "border-red-400/50 text-red-400"
              }`}
            >
              {draftResult.audit_report?.structural_passed ? "✓ Schema & AST Clean" : "✕ Schema/AST Failed"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 ${
                draftResult.audit_report?.starter_failed
                  ? "border-emerald-400/50 text-emerald-400"
                  : "border-red-400/50 text-red-400"
              }`}
            >
              {draftResult.audit_report?.starter_failed ? "✓ Buggy Starter Confirmed" : "✕ Starter Did Not Fail"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 ${
                draftResult.audit_report?.solution_passed
                  ? "border-emerald-400/50 text-emerald-400"
                  : "border-red-400/50 text-red-400"
              }`}
            >
              {draftResult.audit_report?.solution_passed ? "✓ Reference Solution Passes" : "✕ Solution Failed"}
            </span>
          </div>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-end gap-3 border-t border-[var(--surface-border)] pt-4">
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          disabled={isGenerating || isPublishing}
          className="min-h-9 rounded border border-[var(--surface-border)] bg-black px-4 py-1.5 text-xs font-medium text-white hover:border-white disabled:opacity-50"
        >
          Close
        </button>

        <button
          type="button"
          onClick={handlePublishOnly}
          disabled={!canPublish || isPublishing || isGenerating}
          className="min-h-9 rounded border border-white bg-black px-4 py-1.5 text-xs font-medium text-white transition-colors hover:bg-white hover:text-black disabled:cursor-not-allowed disabled:opacity-40"
        >
          {isPublishing ? "Publishing..." : "Publish"}
        </button>

        <button
          type="button"
          onClick={handlePublishAndEnter}
          disabled={!canPublish || isPublishing || isGenerating}
          className="min-h-9 rounded bg-white px-4 py-1.5 text-xs font-medium text-black transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {isPublishing ? "Launching..." : "Publish and Enter Simulation"}
        </button>
      </div>
    </dialog>
  );
}
