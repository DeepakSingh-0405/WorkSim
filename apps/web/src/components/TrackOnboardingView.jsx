"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { updateMyTrack } from "../lib/api";
import { TRACKS } from "../lib/tracks";
import { DarkGeoCanvas } from "./DarkGeoCanvas";

export function TrackOnboardingView({ userEmail, accessToken, initialSelectedTrack }) {
  const router = useRouter();
  const [selectedTrack, setSelectedTrack] = useState(initialSelectedTrack || "swe");
  const [isSaving, setIsSaving] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const techTracks = TRACKS.filter((t) => t.uiFeel === "technical-3d");
  const businessTracks = TRACKS.filter((t) => t.uiFeel === "minimal-editorial");
  const chosenTrack = TRACKS.find((t) => t.id === selectedTrack) || TRACKS[0];

  async function handleConfirm() {
    if (!accessToken || isSaving) return;
    setIsSaving(true);
    setErrorMessage("");
    try {
      await updateMyTrack(accessToken, selectedTrack);
      router.push("/dashboard");
      router.refresh();
    } catch (err) {
      setErrorMessage(err?.message || "Failed to save your selected track.");
      setIsSaving(false);
    }
  }

  return (
    <div className="min-h-dvh bg-black text-white">
      <header className="border-b border-[var(--surface-border)] bg-black">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-2 text-sm font-semibold tracking-tight text-white">
            <span aria-hidden="true" className="inline-block h-2.5 w-2.5 border border-white" />
            <span>WorkSim</span>
          </div>
          <span className="font-mono text-xs text-[var(--text-muted)]">
            Step 2 of 2 · Track Setup {userEmail ? `· ${userEmail}` : ""}
          </span>
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-4xl px-6 py-12">
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white">
            Choose your career track.
          </h1>
          <p className="max-w-xl text-sm text-[var(--text-muted)]">
            Your dashboard focuses strictly on one track at a time. You can switch tracks anytime from your user menu.
          </p>
        </div>

        {errorMessage && (
          <p role="alert" className="mt-5 rounded border border-red-400/50 bg-black p-3 text-xs text-red-400">
            {errorMessage}
          </p>
        )}

        <div className="mt-8 space-y-6">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
              Technical Tracks · Animated + Subtle Dark 3D
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {techTracks.map((track) => {
                const active = selectedTrack === track.id;
                return (
                  <button
                    key={track.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedTrack(track.id)}
                    data-track={track.id}
                    className={`relative overflow-hidden rounded border bg-black p-5 text-left transition-colors ${
                      active ? "border-white" : "border-[var(--surface-border)] hover:border-[var(--surface-border-strong)]"
                    }`}
                  >
                    <div className="pointer-events-none absolute -right-6 -top-6 h-28 w-28 opacity-45">
                      <DarkGeoCanvas accentColor={active ? track.accentHex : "#ffffff"} opacity={active ? 0.55 : 0.22} />
                    </div>
                    <div className="relative flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: "var(--track-accent)" }}
                        />
                        <span className="text-sm font-semibold text-white">{track.name}</span>
                      </div>
                      <span className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                        {active ? "Selected" : track.shortName}
                      </span>
                    </div>
                    <p className="relative mt-1 font-mono text-[11px] text-[var(--text-muted)]">{track.role}</p>
                    <p className="relative mt-2.5 text-xs leading-5 text-[var(--text-muted)]">{track.summary}</p>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <p className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
              Business &amp; Product Tracks · Calm Minimal UI
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {businessTracks.map((track) => {
                const active = selectedTrack === track.id;
                return (
                  <button
                    key={track.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedTrack(track.id)}
                    data-track={track.id}
                    className={`rounded border bg-black p-5 text-left transition-colors ${
                      active ? "border-white" : "border-[var(--surface-border)] hover:border-[var(--surface-border-strong)]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: "var(--track-accent)" }}
                        />
                        <span className="text-sm font-semibold text-white">{track.name}</span>
                      </div>
                      <span className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                        {active ? "Selected" : track.shortName}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">{track.role}</p>
                    <p className="mt-2.5 text-xs leading-5 text-[var(--text-muted)]">{track.summary}</p>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-[var(--surface-border)] pt-6">
          <p className="font-mono text-xs text-[var(--text-muted)]">
            Selected track: <span className="text-white">{chosenTrack.name}</span>
          </p>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={isSaving}
            className="min-h-11 rounded bg-white px-6 py-2.5 text-sm font-medium text-black transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {isSaving ? "Setting up workspace..." : "Continue to Dashboard →"}
          </button>
        </div>
      </main>
    </div>
  );
}
