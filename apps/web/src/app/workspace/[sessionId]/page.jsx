import Link from "next/link";
import { redirect } from "next/navigation";
import { TrackWorkspaceLoader } from "../../../components/workspace/TrackWorkspaceLoader";
import { getSessionDetail } from "../../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../../lib/supabase/server";

export const metadata = {
  title: "Simulation Workspace | WorkSim",
};

export default async function WorkspacePage({ params }) {
  const { sessionId } = await params;

  if (!isSupabaseConfigured()) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Workspace Setup Required</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Configure Supabase environment variables before opening a simulation session.
        </p>
      </main>
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(`/login?next=${encodeURIComponent(`/workspace/${sessionId}`)}`);
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  let initialSession = null;
  let loadError = "";

  if (session?.access_token) {
    try {
      initialSession = await getSessionDetail(session.access_token, sessionId);
    } catch (err) {
      loadError = err?.message || "Failed to load simulation session.";
    }
  } else {
    loadError = "No active access token found. Please sign in again.";
  }

  if (!initialSession) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-xl font-semibold text-[var(--text-primary)]">Cannot Open Workspace</h1>
        <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
          {loadError || "Simulation session could not be loaded."}
        </p>
        <div>
          <Link
            href="/dashboard"
            className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] px-4 py-2 text-xs font-medium text-[var(--text-primary)]"
          >
            Back to dashboard
          </Link>
        </div>
      </main>
    );
  }

  return (
    <TrackWorkspaceLoader
      userEmail={user.email || ""}
      accessToken={session.access_token}
      initialSession={initialSession}
    />
  );
}
