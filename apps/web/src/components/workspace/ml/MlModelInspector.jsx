"use client";

import { useState } from "react";

function safeParseJson(raw) {
  try {
    const parsed = JSON.parse(raw || "{}");
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

export function MlModelInspector({
  candidateModels,
  files,
  onChangeFileContent,
  onSaveDraft,
  onSelectModelInspect,
  isSaving,
  isDirty,
  isReadOnly,
  submittedFiles,
}) {
  const [showRawJson, setShowRawJson] = useState(false);

  const activeFiles =
    isReadOnly && submittedFiles && typeof submittedFiles === "object" ? submittedFiles : files;
  const experimentPlan = safeParseJson(activeFiles?.["experiment_plan.json"]);
  const prodReadiness = safeParseJson(activeFiles?.["production_readiness.json"]);
  const models = Array.isArray(candidateModels) ? candidateModels : [];

  function updateExperimentField(field, value) {
    if (isReadOnly) return;
    const next = { ...experimentPlan, [field]: value };
    onChangeFileContent("experiment_plan.json", JSON.stringify(next, null, 2) + "\n");
  }

  function updateProdField(field, value) {
    if (isReadOnly) return;
    const next = { ...prodReadiness, [field]: value };
    onChangeFileContent("production_readiness.json", JSON.stringify(next, null, 2) + "\n");
  }

  function handleSelectCandidate(modelId) {
    if (isReadOnly) return;
    updateExperimentField("selected_model", modelId);
    onSelectModelInspect?.(modelId);
  }

  return (
    <div className="space-y-4 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--surface-border)] pb-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Model Inspector &amp; Experiment Config
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Compare benchmarked candidate models, tune experiment design, and set production guardrails.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowRawJson((prev) => !prev)}
            className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
          >
            {showRawJson ? "Structured Form" : "Inspect Raw JSON"}
          </button>
          {!isReadOnly && (
            <button
              type="button"
              onClick={onSaveDraft}
              disabled={isSaving || !isDirty}
              className="min-h-8 rounded bg-[var(--track-accent)] px-3 py-1 text-xs font-medium text-white hover:opacity-90 disabled:opacity-50"
            >
              {isSaving ? "Saving..." : isDirty ? "Save Draft" : "Draft Saved"}
            </button>
          )}
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {models.map((model) => {
          const isSelected = experimentPlan.selected_model === model.id;
          return (
            <article
              key={model.id}
              className={`flex flex-col justify-between gap-2 rounded-md border p-3 text-xs ${
                isSelected
                  ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)]"
                  : "border-[var(--surface-border)] bg-[var(--surface-bg)]"
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-1">
                  <h3 className="font-semibold text-[var(--text-primary)]">{model.name}</h3>
                  {isSelected && (
                    <span className="rounded bg-[var(--track-accent)] px-1.5 py-0.5 text-[10px] font-medium text-white">
                      Selected
                    </span>
                  )}
                </div>
                <dl className="grid grid-cols-2 gap-1 font-mono text-[11px]">
                  <div>
                    <dt className="text-[var(--text-muted)]">PR-AUC</dt>
                    <dd className="font-semibold">{model.pr_auc}</dd>
                  </div>
                  <div>
                    <dt className="text-[var(--text-muted)]">Brier</dt>
                    <dd className="font-semibold">{model.brier_score}</dd>
                  </div>
                  <div>
                    <dt className="text-[var(--text-muted)]">Recall@5%FPR</dt>
                    <dd className="font-semibold">{model.recall_at_5fpr}</dd>
                  </div>
                  <div>
                    <dt className="text-[var(--text-muted)]">p99 Latency</dt>
                    <dd className="font-semibold">{model.p99_latency_ms}ms</dd>
                  </div>
                </dl>
                <p className="text-[11px] text-[var(--text-muted)]">{model.shift_resilience}</p>
              </div>

              <button
                type="button"
                disabled={isReadOnly}
                onClick={() => handleSelectCandidate(model.id)}
                className="min-h-8 w-full rounded border border-[var(--surface-border)] bg-[var(--surface-card)] px-2 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
              >
                {isSelected ? "Active Candidate" : `Select ${model.id}`}
              </button>
            </article>
          );
        })}
      </div>

      {showRawJson ? (
        <div className="grid gap-3 md:grid-cols-2 text-xs">
          <div>
            <label htmlFor="raw-experiment-json" className="mb-1 block font-medium text-[var(--text-primary)]">
              experiment_plan.json
            </label>
            <textarea
              id="raw-experiment-json"
              rows={9}
              disabled={isReadOnly}
              value={activeFiles?.["experiment_plan.json"] || ""}
              onChange={(e) => onChangeFileContent("experiment_plan.json", e.target.value)}
              className="w-full rounded border border-[var(--surface-border)] bg-black p-2 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
            />
          </div>
          <div>
            <label htmlFor="raw-prod-json" className="mb-1 block font-medium text-[var(--text-primary)]">
              production_readiness.json
            </label>
            <textarea
              id="raw-prod-json"
              rows={9}
              disabled={isReadOnly}
              value={activeFiles?.["production_readiness.json"] || ""}
              onChange={(e) => onChangeFileContent("production_readiness.json", e.target.value)}
              className="w-full rounded border border-[var(--surface-border)] bg-black p-2 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
            />
          </div>
        </div>
      ) : (
        <div className="grid gap-4 border-t border-[var(--surface-border)] pt-4 md:grid-cols-2 text-xs">
          <div className="space-y-3">
            <h3 className="font-semibold text-[var(--text-primary)]">Experiment Design (`experiment_plan.json`)</h3>

            <div>
              <label htmlFor="ml-calibration-method" className="mb-1 block font-medium text-[var(--text-muted)]">
                Calibration method
              </label>
              <select
                id="ml-calibration-method"
                disabled={isReadOnly}
                value={experimentPlan.calibration_method || "none"}
                onChange={(e) => updateExperimentField("calibration_method", e.target.value)}
                className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
              >
                <option value="none">none (raw scores)</option>
                <option value="isotonic">isotonic calibration</option>
                <option value="sigmoid">sigmoid / platt scaling</option>
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="ml-decision-threshold" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Decision threshold
                </label>
                <input
                  id="ml-decision-threshold"
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="0.95"
                  disabled={isReadOnly}
                  value={experimentPlan.decision_threshold ?? 0.5}
                  onChange={(e) => updateExperimentField("decision_threshold", Number(e.target.value))}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                />
              </div>

              <div>
                <label htmlFor="ml-validation-split" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Validation split
                </label>
                <select
                  id="ml-validation-split"
                  disabled={isReadOnly}
                  value={experimentPlan.validation_split || "random_shuffle"}
                  onChange={(e) => updateExperimentField("validation_split", e.target.value)}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                >
                  <option value="random_shuffle">random_shuffle</option>
                  <option value="time_based_out_of_time">time_based_out_of_time</option>
                </select>
              </div>
            </div>

            <div>
              <label htmlFor="ml-primary-metric" className="mb-1 block font-medium text-[var(--text-muted)]">
                Primary evaluation metric
              </label>
              <select
                id="ml-primary-metric"
                disabled={isReadOnly}
                value={experimentPlan.primary_metric || "accuracy"}
                onChange={(e) => updateExperimentField("primary_metric", e.target.value)}
                className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
              >
                <option value="accuracy">accuracy</option>
                <option value="pr_auc">pr_auc (Precision-Recall AUC)</option>
                <option value="recall_at_5fpr">recall_at_5fpr</option>
              </select>
            </div>

            <div>
              <label htmlFor="ml-hypothesis" className="mb-1 block font-medium text-[var(--text-muted)]">
                Experiment hypothesis
              </label>
              <textarea
                id="ml-hypothesis"
                rows={2}
                disabled={isReadOnly}
                placeholder="Explain root cause drift (device_age_days PSI, calibration ECE) and why selected model recovers PR-AUC..."
                value={experimentPlan.hypothesis || ""}
                onChange={(e) => updateExperimentField("hypothesis", e.target.value)}
                className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
              />
            </div>
          </div>

          <div className="space-y-3">
            <h3 className="font-semibold text-[var(--text-primary)]">
              Production Rollout (`production_readiness.json`)
            </h3>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="ml-rollout-mode" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Rollout strategy
                </label>
                <select
                  id="ml-rollout-mode"
                  disabled={isReadOnly}
                  value={prodReadiness.rollout_mode || "full_cutover"}
                  onChange={(e) => updateProdField("rollout_mode", e.target.value)}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                >
                  <option value="full_cutover">full_cutover</option>
                  <option value="canary">canary</option>
                  <option value="shadow">shadow</option>
                  <option value="shadow_then_canary">shadow_then_canary</option>
                </select>
              </div>

              <div>
                <label htmlFor="ml-canary-percent" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Canary traffic (%)
                </label>
                <input
                  id="ml-canary-percent"
                  type="number"
                  min="1"
                  max="100"
                  disabled={isReadOnly}
                  value={prodReadiness.canary_percent ?? 100}
                  onChange={(e) => updateProdField("canary_percent", Number(e.target.value))}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="ml-rollback-psi" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Rollback PSI threshold
                </label>
                <input
                  id="ml-rollback-psi"
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="1.0"
                  disabled={isReadOnly}
                  value={prodReadiness.rollback_psi_threshold ?? 0.8}
                  onChange={(e) => updateProdField("rollback_psi_threshold", Number(e.target.value))}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                />
              </div>

              <div>
                <label htmlFor="ml-max-latency" className="mb-1 block font-medium text-[var(--text-muted)]">
                  Max p99 latency (ms)
                </label>
                <input
                  id="ml-max-latency"
                  type="number"
                  min="5"
                  max="200"
                  disabled={isReadOnly}
                  value={prodReadiness.max_p99_latency_ms ?? 100}
                  onChange={(e) => updateProdField("max_p99_latency_ms", Number(e.target.value))}
                  className="w-full rounded border border-[var(--surface-border)] bg-black px-2 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                />
              </div>
            </div>

            <label className="flex items-center gap-2 pt-1 text-xs font-medium text-[var(--text-primary)]">
              <input
                type="checkbox"
                disabled={isReadOnly}
                checked={Boolean(prodReadiness.shadow_logging)}
                onChange={(e) => updateProdField("shadow_logging", e.target.checked)}
              />
              <span>Enable shadow inference logging &amp; calibration telemetry</span>
            </label>
          </div>
        </div>
      )}
    </div>
  );
}
