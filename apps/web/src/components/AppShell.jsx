"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { updateMyTrack } from "../lib/api";
import { createSupabaseBrowserClient } from "../lib/supabase/client";
import { getTrackById, resolveSurfaceMode, TRACKS } from "../lib/tracks";

export function AppShell({
  userEmail,
  activeTrack,
  requestedSurfaceMode,
  accessToken = "",
  onTrackChanged,
  containerWidth = "max-w-7xl",
  children,
}) {
  const pathname = usePathname();
  const router = useRouter();
  const menuId = useId();
  const menuContainerRef = useRef(null);

  const [signingOut, setSigningOut] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [switchingTrack, setSwitchingTrack] = useState(null);
  const [switchError, setSwitchError] = useState("");

  const track = getTrackById(activeTrack);
  const surfaceMode = resolveSurfaceMode(activeTrack, requestedSurfaceMode);
  const isTechTrack = track?.uiFeel === "technical-3d";

  useEffect(() => {
    if (!menuOpen) return undefined;

    function handlePointerDown(event) {
      if (menuContainerRef.current && !menuContainerRef.current.contains(event.target)) {
        setMenuOpen(false);
      }
    }
    function handleKeyDown(event) {
      if (event.key === "Escape") {
        setMenuOpen(false);
      }
    }

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuOpen]);

  async function handleSignOut() {
    if (signingOut) return;
    setSigningOut(true);
    setMenuOpen(false);
    const supabase = createSupabaseBrowserClient();
    if (supabase) {
      await supabase.auth.signOut();
    }
    router.push("/");
    router.refresh();
  }

  async function handleSelectTrack(nextTrackId) {
    if (!nextTrackId || switchingTrack || nextTrackId === activeTrack) {
      setMenuOpen(false);
      return;
    }

    setSwitchingTrack(nextTrackId);
    setSwitchError("");

    try {
      let token = accessToken;
      if (!token) {
        const supabase = createSupabaseBrowserClient();
        const {
          data: { session },
        } = (await supabase?.auth.getSession()) || { data: { session: null } };
        token = session?.access_token || "";
      }
      if (!token) {
        setSwitchError("Session expired. Please sign in again.");
        return;
      }

      const updatedProfile = await updateMyTrack(token, nextTrackId);
      setMenuOpen(false);
      onTrackChanged?.(updatedProfile);
      router.refresh();
      if (pathname.startsWith("/learn/")) {
        router.push(`/learn/${nextTrackId}`);
      } else if (!pathname.startsWith("/dashboard")) {
        router.push("/dashboard");
      }
    } catch (err) {
      setSwitchError(err?.message || "Failed to switch track.");
    } finally {
      setSwitchingTrack(null);
    }
  }

  return (
    <div
      data-track={activeTrack || "default"}
      data-surface-mode={surfaceMode}
      className="min-h-dvh bg-black text-white"
    >
      <header className="sticky top-0 z-30 border-b border-[var(--surface-border)] bg-black">
        <a href="#main-content" className="skip-link visually-hidden text-xs font-medium">
          Skip to main content
        </a>
        <div className={`mx-auto flex ${containerWidth} flex-wrap items-center justify-between gap-4 px-6 py-3`}>
          <div className="flex items-center gap-6">
            <Link
              href={userEmail ? "/dashboard" : "/"}
              className="flex items-center gap-2 text-sm font-semibold tracking-tight text-white"
            >
              <span
                aria-hidden="true"
                className="inline-block h-2.5 w-2.5 border border-white"
                style={{ borderColor: isTechTrack ? "var(--track-accent)" : "#ffffff" }}
              />
              <span>WorkSim</span>
            </Link>

            <nav aria-label="Primary">
              <ul className="flex flex-wrap items-center gap-5 text-xs sm:text-sm">
                <li>
                  <Link
                    href="/dashboard"
                    aria-current={pathname === "/dashboard" ? "page" : undefined}
                    className="inline-flex min-h-9 items-center border-b-2 border-transparent px-1 text-[var(--text-muted)] transition-colors hover:text-white aria-[current=page]:border-white aria-[current=page]:font-medium aria-[current=page]:text-white"
                  >
                    Dashboard
                  </Link>
                </li>
                <li>
                  <Link
                    href={`/learn/${activeTrack || "swe"}`}
                    aria-current={pathname.startsWith("/learn") ? "page" : undefined}
                    className="inline-flex min-h-9 items-center border-b-2 border-transparent px-1 text-[var(--text-muted)] transition-colors hover:text-white aria-[current=page]:border-white aria-[current=page]:font-medium aria-[current=page]:text-white"
                  >
                    Learning Hub
                  </Link>
                </li>
                <li>
                  <Link
                    href="/resources"
                    aria-current={pathname.startsWith("/resources") ? "page" : undefined}
                    className="inline-flex min-h-9 items-center border-b-2 border-transparent px-1 text-[var(--text-muted)] transition-colors hover:text-white aria-[current=page]:border-white aria-[current=page]:font-medium aria-[current=page]:text-white"
                  >
                    Resources
                  </Link>
                </li>
              </ul>
            </nav>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <span className="hidden items-center gap-2 rounded border border-[var(--surface-border)] bg-black px-2.5 py-1 font-mono text-[11px] text-white sm:inline-flex">
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${isTechTrack ? "animate-pulse" : ""}`}
                style={{ backgroundColor: "var(--track-accent)" }}
              />
              {track ? `${track.shortName} · ${isTechTrack ? "3D Tech" : "Minimal"}` : "WorkSim"}
            </span>

            {userEmail ? (
              <div ref={menuContainerRef} className="relative">
                <button
                  type="button"
                  aria-haspopup="menu"
                  aria-expanded={menuOpen}
                  aria-controls={menuId}
                  onClick={() => setMenuOpen((prev) => !prev)}
                  className="inline-flex min-h-9 items-center gap-2 rounded border border-[var(--surface-border)] bg-black px-3 py-1.5 text-xs font-medium text-white transition-colors hover:border-white"
                >
                  <span className="max-w-[180px] truncate">{userEmail}</span>
                  <span aria-hidden="true" className="text-[10px] text-[var(--text-muted)]">
                    {menuOpen ? "▲" : "▼"}
                  </span>
                </button>

                {menuOpen && (
                  <div
                    id={menuId}
                    role="menu"
                    aria-label="User account and track options"
                    data-lenis-prevent
                    className="absolute right-0 top-full z-40 mt-2 max-h-[80vh] w-72 overflow-y-auto rounded border border-[var(--surface-border-strong)] bg-black p-2 shadow-2xl"
                  >
                    <div className="border-b border-[var(--surface-border)] px-2.5 py-2">
                      <p className="truncate text-xs font-medium text-white">{userEmail}</p>
                      <p className="mt-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                        Active Track: {track ? track.name : "Unset"}
                      </p>
                    </div>

                    <div className="border-b border-[var(--surface-border)] py-2">
                      <p className="px-2.5 pb-1 font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                        Switch Career Track
                      </p>
                      {switchError && (
                        <p role="alert" className="px-2.5 py-1 text-[11px] text-red-400">
                          {switchError}
                        </p>
                      )}
                      {TRACKS.map((item) => {
                        const isSelected = item.id === activeTrack;
                        const isSaving = switchingTrack === item.id;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            role="menuitemradio"
                            aria-checked={isSelected}
                            disabled={Boolean(switchingTrack)}
                            onClick={() => handleSelectTrack(item.id)}
                            className={`flex w-full items-center justify-between gap-2 rounded px-2.5 py-1.5 text-left text-xs transition-colors ${
                              isSelected
                                ? "bg-white font-medium text-black"
                                : "text-white hover:border hover:border-[var(--surface-border)]"
                            }`}
                          >
                            <span>
                              {item.shortName} · {item.name}
                            </span>
                            <span className="font-mono text-[10px]">
                              {isSaving ? "..." : isSelected ? "Active" : ""}
                            </span>
                          </button>
                        );
                      })}
                    </div>

                    <div className="border-b border-[var(--surface-border)] py-1.5">
                      <Link
                        href={`/learn/${activeTrack || "swe"}`}
                        role="menuitem"
                        onClick={() => setMenuOpen(false)}
                        className="block rounded px-2.5 py-1.5 text-xs text-white hover:underline"
                      >
                        Learning Hub
                      </Link>
                      <Link
                        href="/resources"
                        role="menuitem"
                        onClick={() => setMenuOpen(false)}
                        className="block rounded px-2.5 py-1.5 text-xs text-white hover:underline"
                      >
                        Suggested Resources
                      </Link>
                    </div>

                    <div className="pt-1.5">
                      <button
                        type="button"
                        role="menuitem"
                        onClick={handleSignOut}
                        disabled={signingOut}
                        className="w-full rounded border border-[var(--surface-border)] bg-black px-2.5 py-1.5 text-left text-xs font-medium text-white hover:border-white disabled:opacity-50"
                      >
                        {signingOut ? "Signing out..." : "Sign out"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <Link
                href="/login"
                className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 font-medium text-white hover:border-white"
              >
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className={`mx-auto ${containerWidth} px-6 py-6`}>
        {children}
      </main>
    </div>
  );
}
