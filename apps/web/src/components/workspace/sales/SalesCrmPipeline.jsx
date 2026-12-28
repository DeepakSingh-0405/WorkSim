"use client";

export function SalesCrmPipeline({
  pipeline,
  strategy,
  onUpdateStrategy,
  onInspectCrm,
  isReadOnly,
}) {
  const deals = Array.isArray(pipeline) ? pipeline : [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          CRM Pipeline &amp; MEDDIC (`deal_strategy.json`)
        </h3>
        <button
          type="button"
          onClick={onInspectCrm}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record CRM Inspection
        </button>
      </div>

      <div className="grid gap-2.5 md:grid-cols-3">
        {deals.map((deal) => (
          <article
            key={deal.id}
            className={`rounded-md border p-2.5 text-xs ${
              deal.is_primary
                ? "border-[var(--track-accent)] bg-[var(--track-accent-soft)]"
                : "border-[var(--surface-border)] bg-[var(--surface-bg)]"
            }`}
          >
            <div className="flex items-center justify-between gap-1">
              <span className="font-semibold text-[var(--text-primary)]">{deal.account}</span>
              <span className="font-mono text-[11px] font-semibold">
                ${Number(deal.arr_potential_usd || 0).toLocaleString()}
              </span>
            </div>
            <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
              {deal.stage} · {deal.target_seats} seats
            </p>
            <p className="mt-1 text-[11px] text-[var(--text-muted)]">
              Champion: {deal.champion} · EB: {deal.economic_buyer}
            </p>
          </article>
        ))}
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">MEDDIC Metrics (Quantified ROI)</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={strategy?.meddic_metrics ?? ""}
            onChange={(e) => onUpdateStrategy("meddic_metrics", e.target.value)}
            placeholder="e.g., $240k/yr manual audit savings (~4.2 month payback)"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Economic Buyer</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={strategy?.economic_buyer ?? ""}
            onChange={(e) => onUpdateStrategy("economic_buyer", e.target.value)}
            placeholder="e.g., David Vance (CFO)"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Champion</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={strategy?.champion ?? ""}
            onChange={(e) => onUpdateStrategy("champion", e.target.value)}
            placeholder="e.g., Maya Lin (VP Engineering)"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Decision Criteria</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={strategy?.decision_criteria ?? ""}
            onChange={(e) => onUpdateStrategy("decision_criteria", e.target.value)}
            placeholder="e.g., SOC2 Type II + SAML SSO & <6m payback"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Identified Pain</span>
          <textarea
            rows={2}
            disabled={isReadOnly}
            value={strategy?.identified_pain ?? ""}
            onChange={(e) => onUpdateStrategy("identified_pain", e.target.value)}
            placeholder="Manual compliance audits stall engineering releases..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Discovery &amp; Call Notes</span>
          <textarea
            rows={2}
            disabled={isReadOnly}
            value={strategy?.discovery_notes ?? ""}
            onChange={(e) => onUpdateStrategy("discovery_notes", e.target.value)}
            placeholder="Multi-threading plan across CFO, CISO, and VP Eng..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>
    </div>
  );
}
