"use client";

import Link from "next/link";
import { useState } from "react";
import { BackendStatus } from "./BackendStatus";
import { DarkGeoCanvas } from "./DarkGeoCanvas";

const DOC_TABS = [
  {
    id: "overview",
    label: "Overview",
    title: "Truth Boundary Architecture",
    body: "WorkSim keeps the simulation engine authoritative. You investigate realistic incidents in isolated track environments while every submission is verified deterministically.",
    snippet: `{
  "core_axiom": "AI proposes. Engine validates. App owns truth.",
  "tracks": ["swe", "ml", "pm", "sales", "devops", "fde"],
  "auth_entry": {
    "guest": "/",
    "authenticated": "/dashboard",
    "new_signup": "/onboarding/track"
  }
}`,
  },
  {
    id: "audit",
    label: "Scenario Audit Gate",
    title: "Mandatory Verification Before Play",
    body: "Every generated simulation must pass AST safety inspection, schema validation, failing-starter confirmation, and 100% passing-solution execution before it can be published.",
    snippet: `{
  "lifecycle": ["DRAFT", "AUDITING", "READY", "PUBLISHED"],
  "mandatory_gates": [
    "schema_and_ast_clean",
    "starter_must_fail_tests",
    "reference_solution_must_pass_100pct"
  ]
}`,
  },
  {
    id: "tracks",
    label: "Track Experience",
    title: "Adaptive Surface Modes",
    body: "Technical tracks blend minimal interfaces with subtle dark 3D topology & animated telemetry; business tracks stay calm, quiet, and distraction-free.",
    snippet: `{
  "technical_3d": ["swe", "ml", "devops", "fde"],
  "minimal_editorial": ["pm", "sales"],
  "rubric_sum": 100.0
}`,
  },
];

export function LandingView() {
  const [activeDocId, setActiveDocId] = useState("overview");
  const activeDoc = DOC_TABS.find((t) => t.id === activeDocId) || DOC_TABS[0];

  return (
    <div className="min-h-dvh bg-black text-white">
      <header className="sticky top-0 z-30 border-b border-[var(--surface-border)] bg-black">
        <a href="#main-content" className="skip-link visually-hidden text-xs font-medium">
          Skip to main content
        </a>
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-8">
            <Link href="/" className="flex items-center gap-2 text-sm font-semibold tracking-tight text-white">
              <span aria-hidden="true" className="inline-block h-2.5 w-2.5 border border-white" />
              <span>WorkSim</span>
            </Link>
            <nav aria-label="Landing navigation" className="hidden sm:block">
              <ul className="flex items-center gap-6 text-xs text-[var(--text-muted)]">
                <li>
                  <a href="#about" className="hover:text-white">
                    About
                  </a>
                </li>
                <li>
                  <a href="#working" className="hover:text-white">
                    How it works
                  </a>
                </li>
                <li>
                  <a href="#docs" className="hover:text-white">
                    Docs
                  </a>
                </li>
                <li>
                  <Link href="/dashboard" className="hover:text-white">
                    Dashboard
                  </Link>
                </li>
              </ul>
            </nav>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <Link
              href="/login"
              className="inline-flex min-h-9 items-center px-3 py-1.5 font-medium text-[var(--text-muted)] hover:text-white"
            >
              Sign in
            </Link>
            <Link
              href="/signup"
              className="inline-flex min-h-9 items-center rounded bg-white px-4 py-1.5 font-medium text-black transition-opacity hover:opacity-90"
            >
              Start free
            </Link>
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1}>
        {/* Minimal Hero Section with subtle dark 3D wireframe geometry */}
        <section className="relative overflow-hidden border-b border-[var(--surface-border)] bg-black">
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center opacity-75">
            <div className="h-[460px] w-[460px] sm:h-[560px] sm:w-[560px]">
              <DarkGeoCanvas accentColor="#ffffff" opacity={0.32} />
            </div>
          </div>

          <div className="relative mx-auto flex min-h-[76vh] max-w-4xl flex-col items-center justify-center px-6 py-24 text-center">
            <p className="font-mono text-[11px] uppercase tracking-[0.25em] text-[var(--text-muted)]">
              Practice work, not courses
            </p>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-white sm:text-6xl">
              Prove how you handle real work before day one.
            </h1>
            <p className="mt-5 max-w-xl text-sm leading-6 text-[var(--text-muted)] sm:text-base">
              Pick one career track, debug live incidents with specialist AI teammates, and earn verified scorecards in isolated sandboxes.
            </p>

            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Link
                href="/signup"
                className="inline-flex min-h-11 items-center rounded bg-white px-6 py-2.5 text-sm font-medium text-black transition-opacity hover:opacity-90"
              >
                Create account &amp; choose track
              </Link>
              <a
                href="#docs"
                className="inline-flex min-h-11 items-center rounded border border-[var(--surface-border)] bg-black px-6 py-2.5 text-sm font-medium text-white transition-colors hover:border-white"
              >
                Read mini docs
              </a>
            </div>
          </div>

          <div className="relative border-t border-[var(--surface-border)] bg-black">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-6 py-3 font-mono text-[11px] text-[var(--text-muted)]">
              <span>Technical (Animated + Dark 3D): SWE · ML · DevOps · FDE</span>
              <span>Business (Minimal Calm UI): PM · Sales</span>
            </div>
          </div>
        </section>

        {/* About */}
        <section id="about" className="border-b border-[var(--surface-border)] bg-black py-20">
          <div className="mx-auto max-w-6xl px-6">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--text-muted)]">About WorkSim</p>
            <h2 className="mt-2 max-w-2xl text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              AI proposes scenarios. The engine verifies truth.
            </h2>

            <div className="mt-10 grid gap-4 md:grid-cols-3">
              <article className="rounded border border-[var(--surface-border)] bg-black p-6">
                <p className="font-mono text-xs text-white">01 · Dedicated Single-Track Focus</p>
                <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">
                  Select one track right after registration so your dashboard stays focused on your role, rubrics, and score progression.
                </p>
              </article>
              <article className="rounded border border-[var(--surface-border)] bg-black p-6">
                <p className="font-mono text-xs text-white">02 · Isolated Verification</p>
                <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">
                  Code tracks run inside locked Python 3.13 sandboxes; PM, ML, Sales, and DevOps validate deterministically against strict rules.
                </p>
              </article>
              <article className="rounded border border-[var(--surface-border)] bg-black p-6">
                <p className="font-mono text-xs text-white">03 · Targeted Remediation</p>
                <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">
                  Every evaluated simulation feeds directly into your overall rubric skill graph and curated follow-up Learning Hub resources.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* How It Works */}
        <section id="working" className="border-b border-[var(--surface-border)] bg-black py-20">
          <div className="mx-auto max-w-6xl px-6">
            <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--text-muted)]">How It Works</p>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Four steps from signup to verified skill proof.
            </h2>

            <ol className="mt-8 divide-y divide-[var(--surface-border)] border-y border-[var(--surface-border)]">
              <li className="grid gap-2 py-5 sm:grid-cols-12 sm:items-center">
                <span className="font-mono text-xs text-[var(--text-muted)] sm:col-span-2">STEP 01</span>
                <span className="text-sm font-medium text-white sm:col-span-4">Sign up &amp; select one track</span>
                <span className="text-sm text-[var(--text-muted)] sm:col-span-6">
                  Pick your career track immediately after signup. Switch anytime from your user menu.
                </span>
              </li>
              <li className="grid gap-2 py-5 sm:grid-cols-12 sm:items-center">
                <span className="font-mono text-xs text-[var(--text-muted)] sm:col-span-2">STEP 02</span>
                <span className="text-sm font-medium text-white sm:col-span-4">Pick or generate a scenario</span>
                <span className="text-sm text-[var(--text-muted)] sm:col-span-6">
                  Launch curated scenarios or generate an audited custom practice incident inside Scenario Studio.
                </span>
              </li>
              <li className="grid gap-2 py-5 sm:grid-cols-12 sm:items-center">
                <span className="font-mono text-xs text-[var(--text-muted)] sm:col-span-2">STEP 03</span>
                <span className="text-sm font-medium text-white sm:col-span-4">Resolve live in track workspace</span>
                <span className="text-sm text-[var(--text-muted)] sm:col-span-6">
                  Work inside Monaco, DuckDB, CPQ, or Grafana tools while messaging specialist @colleagues over SSE.
                </span>
              </li>
              <li className="grid gap-2 py-5 sm:grid-cols-12 sm:items-center">
                <span className="font-mono text-xs text-[var(--text-muted)] sm:col-span-2">STEP 04</span>
                <span className="text-sm font-medium text-white sm:col-span-4">Review rubric &amp; suggested resources</span>
                <span className="text-sm text-[var(--text-muted)] sm:col-span-6">
                  Receive deterministic 5-dimension scores and personalized remediation resources on your dashboard.
                </span>
              </li>
            </ol>
          </div>
        </section>

        {/* Mini Docs */}
        <section id="docs" className="border-b border-[var(--surface-border)] bg-black py-20">
          <div className="mx-auto max-w-6xl px-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <p className="font-mono text-[11px] uppercase tracking-[0.2em] text-[var(--text-muted)]">Mini Docs</p>
                <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white">Platform Rules &amp; Spec</h2>
              </div>
              <div role="tablist" aria-label="Mini docs topics" className="flex flex-wrap gap-2">
                {DOC_TABS.map((tab) => {
                  const selected = tab.id === activeDoc.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={selected}
                      onClick={() => setActiveDocId(tab.id)}
                      className={`min-h-9 rounded border px-3 py-1.5 font-mono text-xs transition-colors ${
                        selected
                          ? "border-white bg-white font-medium text-black"
                          : "border-[var(--surface-border)] bg-black text-white hover:border-white"
                      }`}
                    >
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="mt-6 grid gap-6 lg:grid-cols-2">
              <div className="flex flex-col justify-between gap-6 rounded border border-[var(--surface-border)] bg-black p-6">
                <div>
                  <h3 className="text-base font-medium text-white">{activeDoc.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-[var(--text-muted)]">{activeDoc.body}</p>
                </div>
                <BackendStatus />
              </div>

              <pre className="overflow-x-auto rounded border border-[var(--surface-border)] bg-black p-6 font-mono text-xs leading-6 text-white">
                <code>{activeDoc.snippet}</code>
              </pre>
            </div>
          </div>
        </section>
      </main>

      <footer className="bg-black py-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 text-xs text-[var(--text-muted)]">
          <span>WorkSim · Pure Black Simulation Platform</span>
          <div className="flex items-center gap-5">
            <Link href="/login" className="hover:text-white">
              Sign in
            </Link>
            <Link href="/signup" className="hover:text-white">
              Create account
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
