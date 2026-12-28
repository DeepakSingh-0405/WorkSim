"use client";

const KANBAN_COLUMNS = [
  { key: "now", label: "Now (Sprint Cap: 2)" },
  { key: "next", label: "Next" },
  { key: "later", label: "Later" },
];

function computeRiceScore(item) {
  const reach = Number(item?.reach || 0);
  const impact = Number(item?.impact || 0);
  const confidence = Number(item?.confidence || 0);
  const effort = Math.max(0.5, Number(item?.effort || 1));
  return Math.round(((reach * impact * confidence) / effort) * 10) / 10;
}

export function PmFeatureKanban({
  backlog,
  roadmapPlan,
  onUpdateField,
  onInspectKanban,
  isReadOnly,
}) {
  const items = Array.isArray(backlog) ? backlog : [];
  const itemById = new Map(items.map((item) => [item.id, item]));
  const columns = roadmapPlan?.columns || { now: [], next: [], later: [] };
  const nowCount = Array.isArray(columns.now) ? columns.now.length : 0;

  function moveItem(itemId, targetColumn) {
    if (isReadOnly) return;
    const nextColumns = {
      now: (columns.now || []).filter((id) => id !== itemId),
      next: (columns.next || []).filter((id) => id !== itemId),
      later: (columns.later || []).filter((id) => id !== itemId),
    };
    nextColumns[targetColumn] = [...nextColumns[targetColumn], itemId];
    onUpdateField("columns", nextColumns);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            Feature Kanban &amp; RICE (`roadmap_plan.json`)
          </h3>
          <span
            className={`rounded px-2 py-0.5 text-[11px] font-medium ${
              nowCount > 2
                ? "bg-red-100 text-red-900"
                : nowCount > 0
                  ? "bg-emerald-100 text-emerald-900"
                  : "bg-amber-100 text-amber-900"
            }`}
          >
            Now Sprint Load: {nowCount} / 2
          </span>
        </div>

        <button
          type="button"
          onClick={onInspectKanban}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record Kanban Prioritization
        </button>
      </div>

      <div className="grid gap-3 lg:grid-cols-3">
        {KANBAN_COLUMNS.map((col) => {
          const ids = Array.isArray(columns[col.key]) ? columns[col.key] : [];
          return (
            <section
              key={col.key}
              aria-label={col.label}
              className="flex flex-col gap-2 rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3"
            >
              <div className="flex items-center justify-between border-b border-[var(--surface-border)] pb-2">
                <h4 className="text-xs font-semibold text-[var(--text-primary)]">{col.label}</h4>
                <span className="font-mono text-[11px] text-[var(--text-muted)]">{ids.length}</span>
              </div>

              {ids.length === 0 ? (
                <p className="py-4 text-center text-[11px] text-[var(--text-muted)]">
                  No items assigned
                </p>
              ) : (
                <ul className="space-y-2">
                  {ids.map((id) => {
                    const item = itemById.get(id);
                    if (!item) return null;
                    const rice = computeRiceScore(item);
                    return (
                      <li
                        key={id}
                        className="space-y-2 rounded border border-[var(--surface-border)] bg-[var(--surface-card)] p-2.5 text-xs"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-semibold text-[var(--text-primary)]">{item.title}</span>
                          <span className="shrink-0 rounded bg-[var(--track-accent-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--text-primary)]">
                            RICE {rice}
                          </span>
                        </div>
                        <p className="text-[11px] text-[var(--text-muted)]">
                          {item.owner_team} · R:{item.reach} I:{item.impact} C:{item.confidence} E:{item.effort}
                        </p>
                        <p className="text-[11px] leading-4 text-[var(--text-muted)]">{item.summary}</p>
                        {!isReadOnly && (
                          <div className="flex flex-wrap gap-1 pt-1">
                            {KANBAN_COLUMNS.filter((target) => target.key !== col.key).map((target) => (
                              <button
                                key={target.key}
                                type="button"
                                onClick={() => moveItem(id, target.key)}
                                aria-label={`Move ${item.title} to ${target.key}`}
                                className="rounded border border-[var(--surface-border)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                              >
                                Move to {target.key.toUpperCase()}
                              </button>
                            ))}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          );
        })}
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Prioritization Framework</span>
          <select
            disabled={isReadOnly}
            value={roadmapPlan?.prioritization_framework || "gut_feel"}
            onChange={(e) => onUpdateField("prioritization_framework", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="gut_feel">gut_feel</option>
            <option value="RICE">RICE (Reach x Impact x Confidence / Effort)</option>
            <option value="MoSCoW">MoSCoW</option>
          </select>
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">RICE Prioritization Rationale</span>
          <textarea
            rows={2}
            disabled={isReadOnly}
            value={roadmapPlan?.rice_rationale ?? ""}
            onChange={(e) => onUpdateField("rice_rationale", e.target.value)}
            placeholder="Explain top RICE scores in Now vs items deferred to Later..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">
            Stakeholder &amp; Security Tradeoff Note
          </span>
          <textarea
            rows={2}
            disabled={isReadOnly}
            value={roadmapPlan?.stakeholder_tradeoff_note ?? ""}
            onChange={(e) => onUpdateField("stakeholder_tradeoff_note", e.target.value)}
            placeholder="Explain Engineering sprint cap and Enterprise SAML compliance safeguard..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>
    </div>
  );
}
