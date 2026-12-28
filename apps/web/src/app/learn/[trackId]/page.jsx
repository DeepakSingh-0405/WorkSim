import Link from "next/link";
import { redirect } from "next/navigation";
import { LearningHubView } from "../../../components/LearningHubView";
import { getLearningHub } from "../../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../../lib/supabase/server";
import { getTrackById } from "../../../lib/tracks";

export const metadata = {
  title: "Learning Hub | WorkSim",
};

export default async function LearningHubPage({ params, searchParams }) {
  const { trackId } = await params;
  const resolvedSearch = await searchParams;
  const initialQuery = typeof resolvedSearch?.q === "string" ? resolvedSearch.q : "";

  if (!getTrackById(trackId)) {
    redirect("/learn/swe");
  }

  if (!isSupabaseConfigured()) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Configuration Required</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Configure Supabase environment variables before opening the Learning Hub.
        </p>
      </main>
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/");
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  let initialHub = null;
  let loadError = "";

  if (session?.access_token) {
    try {
      initialHub = await getLearningHub(session.access_token, trackId);
    } catch (err) {
      loadError = err?.message || "Failed to load Learning Hub resources.";
    }
  } else {
    loadError = "No active access token found. Please sign in again.";
  }

  if (!initialHub) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-xl font-semibold text-[var(--text-primary)]">Cannot Load Learning Hub</h1>
        <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
          {loadError || "Unable to fetch learning resources."}
        </p>
        <div>
          <Link
            href="/dashboard"
            className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] px-4 py-2 text-xs font-medium text-[var(--text-primary)]"
          >
            Back to Dashboard
          </Link>
        </div>
      </main>
    );
  }

  return (
    <LearningHubView
      userEmail={user.email || ""}
      accessToken={session.access_token}
      initialHub={initialHub}
      trackId={trackId}
      initialQuery={initialQuery}
    />
  );
}
