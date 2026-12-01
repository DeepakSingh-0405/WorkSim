"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { createSupabaseBrowserClient } from "../lib/supabase/client";
import { getTrackById, resolveSurfaceMode } from "../lib/tracks";

export function AppShell({ userEmail, activeTrack, requestedSurfaceMode, children }) {
  const pathname = usePathname();
  const router = useRouter();
  const [signingOut, setSigningOut] = useState(false);

  const track = getTrackById(activeTrack);
  const surfaceMode = resolveSurfaceMode(activeTrack, requestedSurfaceMode);

  async function handleSignOut() {
    if (signingOut) return;
    setSigningOut(true);
    const supabase = createSupabaseBrowserClient();
    if (supabase) {
      await supabase.auth.signOut();
    }
    router.push("/login");
    router.refresh();
  }

  return (
    <div
      data-track={activeTrack || "default"}
      data-surface-mode={surfaceMode}
      className="min-h-dvh bg-[var(--surface-bg)] text-[var(--text-primary)]"
    >
      <header className="border-b border-[var(--surface-border)] bg-[var(--surface-card)]">
        <a href="#main-content" className="skip-link visually-hidden text-xs font-medium">
          Skip to main content
        </a>
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-6 py-3">
          <div className="flex items-center gap-6">
            <Link href="/" className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
              WorkSim
            </Link>
            <nav aria-label="Primary">
              <ul className="flex flex-wrap items-center gap-4 text-sm">
                <li>
                  <Link
                    href="/dashboard"
                    aria-current={pathname === "/dashboard" ? "page" : undefined}
                    className="inline-flex min-h-9 items-center border-b-2 border-transparent px-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[current=page]:border-[var(--track-accent)] aria-[current=page]:font-medium aria-[current=page]:text-[var(--text-primary)]"
                  >
                    Dashboard
                  </Link>
                </li>
                <li>
                  <Link
                    href={`/learn/${activeTrack || "swe"}`}
                    aria-current={pathname.startsWith("/learn") ? "page" : undefined}
                    className="inline-flex min-h-9 items-center border-b-2 border-transparent px-1 text-[var(--text-muted)] hover:text-[var(--text-primary)] aria-[current=page]:border-[var(--track-accent)] aria-[current=page]:font-medium aria-[current=page]:text-[var(--text-primary)]"
                  >
                    Learning Hub
                  </Link>
                </li>
              </ul>
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="rounded border border-[var(--surface-border)] bg-[var(--track-accent-soft)] px-2 py-1 font-medium text-[var(--text-primary)]">
              {track ? `${track.shortName} · ${surfaceMode}` : `Mode · ${surfaceMode}`}
            </span>
            {userEmail ? (
              <>
                <span className="text-[var(--text-muted)]">{userEmail}</span>
                <button
                  type="button"
                  onClick={handleSignOut}
                  disabled={signingOut}
                  className="min-h-9 rounded-md border border-[var(--surface-border)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)] disabled:opacity-50"
                >
                  {signingOut ? "Signing out..." : "Sign out"}
                </button>
              </>
            ) : (
              <Link
                href="/login"
                className="inline-flex min-h-9 items-center rounded-md border border-[var(--surface-border)] px-3 py-1.5 font-medium text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
              >
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="mx-auto max-w-5xl px-6 py-8">
        {children}
      </main>
    </div>
  );
}
