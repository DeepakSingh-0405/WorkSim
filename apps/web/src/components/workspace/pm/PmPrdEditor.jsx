"use client";

export function PmPrdEditor({
  prdDoc,
  onUpdateField,
  onInspectPrd,
  isReadOnly,
}) {
  const userStories = Array.isArray(prdDoc?.user_stories) ? prdDoc.user_stories : [];
  const guardrailsText = Array.isArray(prdDoc?.guardrail_metrics)
    ? prdDoc.guardrail_metrics.join("\n")
    : "";

  function updateStory(index, key, value) {
    if (isReadOnly) return;
    const nextStories = userStories.map((story, idx) =>
      idx === index ? { ...story, [key]: value } : story,
    );
    onUpdateField("user_stories", nextStories);
  }

  function addStory() {
    if (isReadOnly) return;
    const nextNumber = userStories.length + 1;
    onUpdateField("user_stories", [
      ...userStories,
      {
        id: `US-${nextNumber}`,
        role: "",
        goal: "",
        acceptance_criteria: "",
      },
    ]);
  }

  function removeStory(index) {
    if (isReadOnly || userStories.length <= 1) return;
    onUpdateField(
      "user_stories",
      userStories.filter((_, idx) => idx !== index),
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          Product Requirements Document (`prd_document.json`)
        </h3>
        <button
          type="button"
          onClick={onInspectPrd}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record PRD Review
        </button>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">PRD Title</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={prdDoc?.title ?? ""}
            onChange={(e) => onUpdateField("title", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Primary Target Segment</span>
          <select
            disabled={isReadOnly}
            value={prdDoc?.target_segment || "self_serve"}
            onChange={(e) => onUpdateField("target_segment", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="self_serve">self_serve</option>
            <option value="enterprise">enterprise</option>
            <option value="all_workspaces">all_workspaces</option>
          </select>
        </label>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Problem Statement</span>
          <textarea
            rows={3}
            disabled={isReadOnly}
            value={prdDoc?.problem_statement ?? ""}
            onChange={(e) => onUpdateField("problem_statement", e.target.value)}
            placeholder="Describe who is blocked, what changed (mandatory SAML SSO gate), and the Day-7 activation impact..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">
            Quantitative SQL Evidence (from DuckDB)
          </span>
          <textarea
            rows={3}
            disabled={isReadOnly}
            value={prdDoc?.sql_evidence_summary ?? ""}
            onChange={(e) => onUpdateField("sql_evidence_summary", e.target.value)}
            placeholder="Cite cohort activation drop (42% -> 22-24%), SAML funnel drop-off %, and median TTFV delta..."
            className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <div className="space-y-3 rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-xs font-semibold text-[var(--text-primary)]">
            User Stories &amp; Acceptance Criteria ({userStories.length})
          </h4>
          {!isReadOnly && (
            <button
              type="button"
              onClick={addStory}
              className="min-h-7 rounded border border-[var(--surface-border)] bg-[var(--surface-card)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
            >
              Add User Story
            </button>
          )}
        </div>

        <div className="space-y-3">
          {userStories.map((story, idx) => (
            <div
              key={story.id || idx}
              className="space-y-2 rounded border border-[var(--surface-border)] bg-[var(--surface-card)] p-3"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-semibold text-[var(--track-accent)]">
                  {story.id || `US-${idx + 1}`}
                </span>
                {!isReadOnly && userStories.length > 1 && (
                  <button
                    type="button"
                    onClick={() => removeStory(idx)}
                    className="text-[11px] font-medium text-red-700 hover:underline"
                  >
                    Remove {story.id || `US-${idx + 1}`}
                  </button>
                )}
              </div>

              <div className="grid gap-2 md:grid-cols-2">
                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[var(--text-primary)]">
                    Story {idx + 1} Role / Persona
                  </span>
                  <input
                    type="text"
                    disabled={isReadOnly}
                    value={story.role ?? ""}
                    onChange={(e) => updateStory(idx, "role", e.target.value)}
                    placeholder="e.g., Solo self-serve trial user"
                    className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                  />
                </label>

                <label className="block space-y-1 text-xs">
                  <span className="font-medium text-[var(--text-primary)]">
                    Story {idx + 1} User Goal
                  </span>
                  <input
                    type="text"
                    disabled={isReadOnly}
                    value={story.goal ?? ""}
                    onChange={(e) => updateStory(idx, "goal", e.target.value)}
                    placeholder="Create a workspace immediately without IT SAML setup..."
                    className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
                  />
                </label>
              </div>

              <label className="block space-y-1 text-xs">
                <span className="font-medium text-[var(--text-primary)]">
                  Story {idx + 1} Acceptance Criteria (Given / When / Then)
                </span>
                <textarea
                  rows={2}
                  disabled={isReadOnly}
                  value={story.acceptance_criteria ?? ""}
                  onChange={(e) => updateStory(idx, "acceptance_criteria", e.target.value)}
                  placeholder="Given <condition>, when <action>, then <verifiable outcome>..."
                  className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
                />
              </label>
            </div>
          ))}
        </div>
      </div>

      <div className="grid gap-3 md:grid-cols-2">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">North Star Success Metric</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={prdDoc?.north_star_metric ?? ""}
            onChange={(e) => onUpdateField("north_star_metric", e.target.value)}
            placeholder="e.g., Self-serve Day-7 activation rate >= 42% & median TTFV <= 12 min"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Explicit Non-Goals</span>
          <input
            type="text"
            disabled={isReadOnly}
            value={prdDoc?.non_goals ?? ""}
            onChange={(e) => onUpdateField("non_goals", e.target.value)}
            placeholder="e.g., Custom workspace color palettes deferred to Later"
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>
      </div>

      <label className="block space-y-1 text-xs">
        <span className="font-medium text-[var(--text-primary)]">
          Guardrail Metrics (one per line, at least 2)
        </span>
        <textarea
          rows={2}
          disabled={isReadOnly}
          value={guardrailsText}
          onChange={(e) =>
            onUpdateField(
              "guardrail_metrics",
              e.target.value
                .split("\n")
                .map((line) => line.trim())
                .filter(Boolean),
            )
          }
          placeholder={"Enterprise SAML SSO enforcement stays 100% for >=5 seats\nOnboarding IT-blocked support tickets decrease by >= 60%"}
          className="w-full rounded border border-[var(--surface-border)] bg-black p-2 text-xs text-[var(--text-primary)] disabled:opacity-60"
        />
      </label>
    </div>
  );
}
