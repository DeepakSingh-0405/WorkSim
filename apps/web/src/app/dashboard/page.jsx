import Link from "next/link";
import { redirect } from "next/navigation";
import { TrackDashboard } from "../../components/TrackDashboard";
import { getMyProfile } from "../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../lib/supabase/server";

export const metadata = {
  title: "Dashboard | WorkSim",
};

export default async function DashboardPage() {
  if (!isSupabaseConfigured()) {
    return (
      <main id="main-content" className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center gap-4 px-6 py-12">
        <h1 className="text-2xl font-semibold text-[var(--text-primary)]">Dashboard Setup Required</h1>
        <p className="text-sm text-[var(--text-muted)]">
          Configure <code>NEXT_PUBLIC_SUPABASE_URL</code> and <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code> in{" "}
          <code>apps/web/.env.local</code>, then sign in to access your workspace dashboard.
        </p>
        <div>
          <Link
            href="/"
            className="inline-flex min-h-10 items-center rounded-md border border-[var(--surface-border)] px-4 py-2 text-sm font-medium text-[var(--text-primary)]"
          >
            Back to home
          </Link>
        </div>
      </main>
    );
  }

  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login?next=/dashboard");
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  let initialProfile = null;
  let initialLoadError = "";

  if (session?.access_token) {
    try {
      initialProfile = await getMyProfile(session.access_token);
    } catch (err) {
      initialLoadError =
        err?.message || "Could not load your profile from the backend service.";
    }
  } else {
    initialLoadError = "No active access token found. Please sign in again.";
  }

  return (
    <TrackDashboard
      userEmail={user.email || ""}
      accessToken={session?.access_token || ""}
      initialProfile={initialProfile}
      initialLoadError={initialLoadError}
    />
  );
}
