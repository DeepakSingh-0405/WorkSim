"use client";

export function SalesEmailComposer({
  emailText,
  onChangeEmail,
  onInspectEmail,
  isReadOnly,
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
          Executive Email Composer (`customer_email.txt`)
        </h3>
        <button
          type="button"
          onClick={onInspectEmail}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record Email Draft Review
        </button>
      </div>

      <label htmlFor="sales-email-composer" className="block text-xs font-medium text-[var(--text-primary)]">
        Draft Proposal &amp; Objection Response (Champion, CISO &amp; CFO)
      </label>
      <textarea
        id="sales-email-composer"
        rows={11}
        disabled={isReadOnly}
        value={emailText}
        onChange={(e) => onChangeEmail(e.target.value)}
        placeholder="Address Procurement discount request via ROI payback, confirm SOC2 Type II + SAML SSO, and propose dated Mutual Close Plan..."
        className="w-full rounded border border-[var(--surface-border)] bg-black p-3 font-sans text-xs leading-5 text-[var(--text-primary)] disabled:opacity-60"
      />
    </div>
  );
}
