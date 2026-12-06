"use client";

import Link from "next/link";
import { AppShell } from "../AppShell";
import { DevOpsWorkspace } from "./devops/DevOpsWorkspace";
import { FdeWorkspace } from "./fde/FdeWorkspace";
import { MlWorkspace } from "./ml/MlWorkspace";
import { PmWorkspace } from "./pm/PmWorkspace";
import { SalesWorkspace } from "./sales/SalesWorkspace";
import { SweWorkspace } from "./swe/SweWorkspace";

export function TrackWorkspaceLoader({ userEmail, accessToken, initialSession }) {
  const trackId = initialSession?.scenario?.track || "swe";

  let content = null;
  switch (trackId) {
    case "swe":
      content = <SweWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    case "ml":
      content = <MlWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    case "pm":
      content = <PmWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    case "sales":
      content = <SalesWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    case "devops":
      content = <DevOpsWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    case "fde":
      content = <FdeWorkspace accessToken={accessToken} initialSession={initialSession} />;
      break;
    default:
      content = (
        <div className="space-y-3 rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-6">
          <h1 className="text-lg font-semibold text-[var(--text-primary)]">
            Track Workspace Pending
          </h1>
          <p className="text-sm text-[var(--text-muted)]">
            Track <code>{trackId}</code> tools will be added sequentially in Part E after SWE is verified.
          </p>
          <Link
            href="/dashboard"
            className="inline-flex min-h-9 items-center rounded border border-[var(--surface-border)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)]"
          >
            Back to dashboard
          </Link>
        </div>
      );
      break;
  }

  return (
    <AppShell userEmail={userEmail} activeTrack={trackId}>
      {content}
    </AppShell>
  );
}
