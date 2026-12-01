import Link from "next/link";
import { redirect } from "next/navigation";
import { ScorecardView } from "../../../../components/workspace/ScorecardView";
import { getSessionDetail, getSessionScorecard } from "../../../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../../../lib/supabase/server";

export const metadata = {
  title: "Simulation Scorecard | WorkSim",
};

export default async function ScorecardPage({ params }) {
  const { sessionId } = await params;

  if (!isSupabaseConfigured()) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Configuration Required</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Configure Supabase environment variables before viewing a simulation scorecard.
        </p>
      </main>
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect(`/login?next=${encodeURIComponent(`/workspace/${sessionId}/scorecard`)}`);
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  let sessionDetail = null;
  let scorecard = null;
  let loadError = "";

  if (session?.access_token) {
    try {
      [sessionDetail, scorecard] = await Promise.all([
        getSessionDetail(session.access_token, sessionId),
        getSessionScorecard(session.access_token, sessionId),
      ]);
    } catch (err) {
      loadError = err?.message || "Scorecard is not available for this session yet.";
    }
  } else {
    loadError = "No active access token found. Please sign in again.";
  }

  if (!sessionDetail || !scorecard) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-xl font-semibold text-[var(--text-primary)]">Scorecard Unavailable</h1>
        <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
          {loadError || "Submit and evaluate your simulation session first to view your scorecard."}
        </p>
        <div className="flex gap-2">
          <Link
            href={`/workspace/${sessionId}`}
            className="inline-flex min-h-10 items-center rounded-md bg-[var(--track-accent)] px-4 py-2 text-xs font-medium text-white"
          >
            Back to Workspace
          </Link>
          <Link
            href="/dashboard"
            className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] px-4 py-2 text-xs font-medium text-[var(--text-primary)]"
          >
            Dashboard
          </Link>
        </div>
      </main>
    );
  }

  return <ScorecardView userEmail={user.email || ""} session={sessionDetail} scorecard={scorecard} />;
}
