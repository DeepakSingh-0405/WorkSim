import { redirect } from "next/navigation";
import { TrackOnboardingView } from "../../../components/TrackOnboardingView";
import { getMyProfile } from "../../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../../lib/supabase/server";

export const metadata = {
  title: "Select Track | WorkSim",
};

export default async function OnboardingTrackPage() {
  if (!isSupabaseConfigured()) {
    redirect("/");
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

  let initialSelectedTrack = null;
  if (session?.access_token) {
    try {
      const profile = await getMyProfile(session.access_token);
      initialSelectedTrack = profile?.selected_track || null;
    } catch {
      initialSelectedTrack = null;
    }
  }

  return (
    <TrackOnboardingView
      userEmail={user.email || ""}
      accessToken={session?.access_token || ""}
      initialSelectedTrack={initialSelectedTrack}
    />
  );
}
