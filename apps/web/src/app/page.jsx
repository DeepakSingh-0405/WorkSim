import Link from "next/link";
import { BackendStatus } from "../components/BackendStatus";

export default function HomePage() {
  return (
    <main id="main-content" className="mx-auto flex min-h-dvh max-w-3xl flex-col justify-center gap-6 px-6 py-12">
      <div className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-widest text-[var(--text-muted)]">
          WorkSim
        </p>
        <h1 className="text-3xl font-semibold tracking-tight text-[var(--text-primary)]">
          Practice work, not courses.
        </h1>
        <p className="max-w-xl text-sm leading-6 text-[var(--text-muted)]">
          Enter an ambiguous workplace scenario, collaborate with AI colleagues, verify your work, and receive an
          evidence-based scorecard.
        </p>
      </div>

      <nav aria-label="Account actions" className="flex flex-wrap gap-3">
        <Link
          href="/login"
          className="inline-flex min-h-11 items-center rounded-md bg-[var(--track-accent)] px-4 py-2 text-sm font-medium text-white hover:opacity-90"
        >
          Sign in
        </Link>
        <Link
          href="/signup"
          className="inline-flex min-h-11 items-center rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-2 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
        >
          Create account
        </Link>
        <Link
          href="/dashboard"
          className="inline-flex min-h-11 items-center rounded-md border border-[var(--surface-border)] bg-[var(--surface-card)] px-4 py-2 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
        >
          Dashboard
        </Link>
      </nav>

      <BackendStatus />
    </main>
  );
}
