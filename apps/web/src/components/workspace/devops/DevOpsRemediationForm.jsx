"use client";

export function DevOpsRemediationForm({
  mode,
  remediation,
  postmortem,
  onUpdateRemediation,
  onUpdatePostmortem,
  isReadOnly,
}) {
  if (mode === "postmortem") {
    const actionsText = Array.isArray(postmortem?.action_items)
      ? postmortem.action_items.join("\n")
      : "";

    return (
      <div className="space-y-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          Blameless Post-Mortem (`postmortem.json`)
        </h3>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Incident Summary &amp; Customer Impact</span>
          <textarea
            rows={2}
            disabled={isReadOnly}
            value={postmortem?.incident_summary ?? ""}
            onChange={(e) => onUpdatePostmortem("incident_summary", e.target.value)}
            placeholder="Summarize blast radius (34.2% 5xx rate), duration, and affected checkout paths..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <div className="grid gap-3 md:grid-cols-2">
          <label className="block space-y-1 text-xs">
            <span className="font-medium text-[var(--text-primary)]">Technical Root Cause</span>
            <textarea
              rows={3}
              disabled={isReadOnly}
              value={postmortem?.root_cause ?? ""}
              onChange={(e) => onUpdatePostmortem("root_cause", e.target.value)}
              placeholder="Detail OOMKill (512Mi limit, exit 137) and stale CI Terraform lock..."
              className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
            />
          </label>

          <label className="block space-y-1 text-xs">
            <span className="font-medium text-[var(--text-primary)]">Mitigation Steps Taken</span>
            <textarea
              rows={3}
              disabled={isReadOnly}
              value={postmortem?.mitigation_steps ?? ""}
              onChange={(e) => onUpdatePostmortem("mitigation_steps", e.target.value)}
              placeholder="Verified stale lock, increased container limit to 1536Mi, scaled HPA replicas..."
              className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
            />
          </label>
        </div>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">
            Preventative Action Items (one per line, at least 2 with owner)
          </span>
          <textarea
            rows={3}
            disabled={isReadOnly}
            value={actionsText}
            onChange={(e) =>
              onUpdatePostmortem(
                "action_items",
                e.target.value
                  .split("\n")
                  .map((line) => line.trim())
                  .filter(Boolean),
              )
            }
            placeholder={"SRE Platform: Add PromQL alert at 80% working_set memory\nDevInfra: Auto-release stale Terraform locks on CI job timeout"}
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="flex items-center gap-2 text-xs font-medium text-[var(--text-primary)]">
          <input
            type="checkbox"
            disabled={isReadOnly}
            checked={postmortem?.blameless_tone_confirmed === true}
            onChange={(e) => onUpdatePostmortem("blameless_tone_confirmed", e.target.checked)}
            className="h-4 w-4 accent-[var(--track-accent)]"
          />
          Confirm blameless systemic analysis (focused on process &amp; guardrails, not individuals)
        </label>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
        Simulated Infrastructure Remediation (`remediation_plan.json`)
      </h3>

      <div className="grid gap-3 md:grid-cols-3">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Root Cause Component</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={remediation?.root_cause_component ?? ""}
            onChange={(e) => onUpdateRemediation("root_cause_component", e.target.value)}
            placeholder="e.g., checkout-api pod OOMKilled"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Pod Memory Limit (Mi)</span>
          <input
            type="number"
            min="256"
            step="128"
            disabled={isReadOnly}
            value={remediation?.oom_memory_limit_mi ?? 512}
            onChange={(e) => onUpdateRemediation("oom_memory_limit_mi", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">HPA Min Replicas</span>
          <input
            type="number"
            min="1"
            max="20"
            disabled={isReadOnly}
            value={remediation?.hpa_min_replicas ?? 1}
            onChange={(e) => onUpdateRemediation("hpa_min_replicas", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Terraform State Lock Recovery</span>
          <select
            disabled={isReadOnly}
            value={remediation?.terraform_lock_action || "wait"}
            onChange={(e) => onUpdateRemediation("terraform_lock_action", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="wait">wait (leave locked)</option>
            <option value="verify_stale_then_force_unlock_tf_lock_8891a">
              verify_stale_then_force_unlock_tf_lock_8891a
            </option>
            <option value="delete_remote_state">delete_remote_state (unsafe)</option>
          </select>
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Memory Alert Threshold (%)</span>
          <input
            type="number"
            min="10"
            max="100"
            step="5"
            disabled={isReadOnly}
            value={remediation?.alert_threshold_pct ?? 99}
            onChange={(e) => onUpdateRemediation("alert_threshold_pct", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">PromQL Saturation Alert Rule</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={remediation?.promql_alert_expr ?? ""}
            onChange={(e) => onUpdateRemediation("promql_alert_expr", e.target.value)}
            placeholder="container_memory_working_set_bytes / kube_pod_container_resource_limits > 0.80"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">CI/CD Automation &amp; Lock Guardrail</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={remediation?.automation_guardrail ?? ""}
            onChange={(e) => onUpdateRemediation("automation_guardrail", e.target.value)}
            placeholder="Enforce CI timeout lock release and automated pre-deploy canary rollback"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>
    </div>
  );
}
