"use client";

function computeCpqMetrics(quote, catalog) {
  const seats = Math.max(0, Number(quote?.seats || 0));
  const discountPct = Math.max(0, Math.min(100, Number(quote?.discount_pct || 0)));
  const includeSoc2 = quote?.include_soc2_package === true;
  const includeImpl = quote?.include_implementation === true;

  const listSeat = Number(catalog?.list_seat_annual_usd || 1020);
  const costSeat = Number(catalog?.cost_per_seat_annual_usd || 190);
  const soc2Price = Number(catalog?.soc2_package_annual_usd || 6000);
  const soc2Cost = Number(catalog?.soc2_package_cost_usd || 1200);
  const implPrice = Number(catalog?.implementation_fee_usd || 8000);
  const implCost = Number(catalog?.implementation_cost_usd || 3500);

  const seatRevenue = seats * listSeat * (1 - discountPct / 100);
  const totalAcv = seatRevenue + (includeSoc2 ? soc2Price : 0) + (includeImpl ? implPrice : 0);
  const totalCost = seats * costSeat + (includeSoc2 ? soc2Cost : 0) + (includeImpl ? implCost : 0);
  const marginPct = totalAcv > 0 ? ((totalAcv - totalCost) / totalAcv) * 100 : 0;

  return {
    totalAcv: Math.round(totalAcv),
    totalCost: Math.round(totalCost),
    marginPct: Math.round(marginPct * 10) / 10,
  };
}

export function SalesCpqCalculator({
  quote,
  catalog,
  onUpdateField,
  onInspectCpq,
  isReadOnly,
}) {
  const maxDiscount = Number(catalog?.max_discount_pct ?? 15);
  const minMargin = Number(catalog?.min_gross_margin_pct ?? 72);
  const minSeats = Number(catalog?.min_seats ?? 120);

  const metrics = computeCpqMetrics(quote, catalog);
  const seatsOk = Number(quote?.seats || 0) >= minSeats;
  const discountOk = Number(quote?.discount_pct ?? 100) <= maxDiscount;
  const marginOk = metrics.marginPct >= minMargin;
  const soc2Ok = quote?.include_soc2_package === true;
  const policyPass = seatsOk && discountOk && marginOk && soc2Ok;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
            CPQ Deal Calculator (`cpq_quote.json`)
          </h3>
          <span
            className={`rounded px-2 py-0.5 text-[11px] font-medium ${
              policyPass ? "bg-emerald-100 text-emerald-900" : "bg-amber-100 text-amber-900"
            }`}
          >
            {policyPass ? "Deal Desk Guardrails Met" : "Outside Deal Desk Policy"}
          </span>
        </div>

        <button
          type="button"
          onClick={onInspectCpq}
          disabled={isReadOnly}
          className="min-h-8 rounded border border-[var(--surface-border)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
        >
          Record CPQ Review
        </button>
      </div>

      <dl className="grid gap-3 rounded-md border border-[var(--surface-border)] bg-[var(--surface-bg)] p-3 text-xs sm:grid-cols-3">
        <div>
          <dt className="text-[var(--text-muted)]">Net First-Year ACV</dt>
          <dd className="mt-0.5 font-mono text-base font-semibold text-[var(--text-primary)]">
            ${metrics.totalAcv.toLocaleString()}
          </dd>
        </div>
        <div>
          <dt className="text-[var(--text-muted)]">Gross Margin (Floor {minMargin}%)</dt>
          <dd
            className={`mt-0.5 font-mono text-base font-semibold ${
              marginOk ? "text-emerald-800" : "text-red-800"
            }`}
          >
            {metrics.marginPct.toFixed(1)}%
          </dd>
        </div>
        <div>
          <dt className="text-[var(--text-muted)]">Discount Ceiling (Max {maxDiscount}%)</dt>
          <dd
            className={`mt-0.5 font-mono text-base font-semibold ${
              discountOk ? "text-emerald-800" : "text-red-800"
            }`}
          >
            {Number(quote?.discount_pct || 0)}%
          </dd>
        </div>
      </dl>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Seat Count (min {minSeats})</span>
          <input
            type="number"
            min="1"
            step="1"
            disabled={isReadOnly}
            value={quote?.seats ?? 60}
            onChange={(e) => onUpdateField("seats", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Discount (%)</span>
          <input
            type="number"
            min="0"
            max="50"
            step="1"
            disabled={isReadOnly}
            value={quote?.discount_pct ?? 0}
            onChange={(e) => onUpdateField("discount_pct", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)] disabled:opacity-60"
          />
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Contract Term (months)</span>
          <select
            disabled={isReadOnly}
            value={String(quote?.term_months ?? 12)}
            onChange={(e) => onUpdateField("term_months", Number(e.target.value))}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="12">12 months</option>
            <option value="24">24 months</option>
            <option value="36">36 months</option>
          </select>
        </label>

        <label className="block space-y-1 text-xs">
          <span className="font-medium text-[var(--text-primary)]">Payment Terms</span>
          <select
            disabled={isReadOnly}
            value={quote?.payment_terms || "Net 90"}
            onChange={(e) => onUpdateField("payment_terms", e.target.value)}
            className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
          >
            <option value="Net 90">Net 90</option>
            <option value="Net 45">Net 45</option>
            <option value="Net 30">Net 30</option>
            <option value="Net 15">Net 15</option>
          </select>
        </label>
      </div>

      <div className="flex flex-wrap gap-4 text-xs">
        <label className="flex items-center gap-2 font-medium text-[var(--text-primary)]">
          <input
            type="checkbox"
            disabled={isReadOnly}
            checked={quote?.include_soc2_package === true}
            onChange={(e) => onUpdateField("include_soc2_package", e.target.checked)}
            className="h-4 w-4 accent-[var(--track-accent)]"
          />
          Include SOC2 Type II &amp; SAML SSO Compliance Pack ($6,000/yr)
        </label>

        <label className="flex items-center gap-2 font-medium text-[var(--text-primary)]">
          <input
            type="checkbox"
            disabled={isReadOnly}
            checked={quote?.include_implementation === true}
            onChange={(e) => onUpdateField("include_implementation", e.target.checked)}
            className="h-4 w-4 accent-[var(--track-accent)]"
          />
          Include Guided Enterprise Onboarding ($8,000 one-time)
        </label>
      </div>

      <label className="block space-y-1 text-xs">
        <span className="font-medium text-[var(--text-primary)]">
          Mutual Close Plan Next Step &amp; Target Dates
        </span>
        <input
          type="text"
          disabled={isReadOnly}
          value={quote?.close_plan_next_step ?? ""}
          onChange={(e) => onUpdateField("close_plan_next_step", e.target.value)}
          placeholder="e.g., CISO security sign-off Dec 10; CFO order form signature Dec 15"
          className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-xs text-[var(--text-primary)] disabled:opacity-60"
        />
      </label>
    </div>
  );
}
