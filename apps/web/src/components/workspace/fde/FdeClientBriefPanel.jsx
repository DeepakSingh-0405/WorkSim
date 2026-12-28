"use client";

export function FdeClientBriefPanel({
  clientBrief,
  proposal,
  onUpdateProposal,
  onInspectBrief,
  isReadOnly,
}) {
  const requirements = Array.isArray(clientBrief?.requirements) ? clientBrief.requirements : [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Client Briefing &amp; Cutover Architecture (`client_proposal.json`)
          </h3>
          <p className="text-xs text-[var(--text-muted)]">
            {clientBrief?.client_name || "Enterprise Client"} · Sponsor:{" "}
            {clientBrief?.executive_sponsor || "Stakeholder"} · Go-Live:{" "}
            {clientBrief?.go_live_window || "Scheduled"}
          </p>
        </div>

        <button
          type="button"
          onClick={onInspectBrief}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record Client Brief Review
        </button>
      </div>

      {requirements.length > 0 && (
        <div className="rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3 text-xs">
          <h4 className="font-semibold text-[var(--text-primary)]">Client Technical Requirements</h4>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[var(--text-primary)]">
            {requirements.map((req, idx) => (
              <li key={idx}>{req}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Zero-Downtime Cutover Strategy</span>
          <select
            disabled={isReadOnly}
            value={proposal?.cutover_strategy || "big_bang"}
            onChange={(e) => onUpdateProposal("cutover_strategy", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="big_bang">big_bang</option>
            <option value="zero_downtime_rolling">zero_downtime_rolling</option>
            <option value="canary_dual_secret">canary_dual_secret</option>
          </select>
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Client Stakeholder Next Step</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={proposal?.stakeholder_next_step ?? ""}
            onChange={(e) => onUpdateProposal("stakeholder_next_step", e.target.value)}
            placeholder="e.g., Confirm InfoSec & Claire Novak sign-off ahead of Friday 22:00 UTC cutover"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Adapter Architecture Summary</span>
          <textarea
            rows={3}
            disabled={isReadOnly}
            value={proposal?.architecture_summary ?? ""}
            onChange={(e) => onUpdateProposal("architecture_summary", e.target.value)}
            placeholder="Describe HMAC-SHA256 verification and legacy schema normalization adapter..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Dual-Secret Key Rotation Plan</span>
          <textarea
            rows={3}
            disabled={isReadOnly}
            value={proposal?.dual_secret_rotation_plan ?? ""}
            onChange={(e) => onUpdateProposal("dual_secret_rotation_plan", e.target.value)}
            placeholder="Accept primary_secret and secondary_secret during 24h overlap before retiring old key..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>
    </div>
  );
}
