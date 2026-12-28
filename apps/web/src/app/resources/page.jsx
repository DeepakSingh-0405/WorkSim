import { redirect } from "next/navigation";
import { SuggestedResourcesView } from "../../components/SuggestedResourcesView";
import {
  getLearningHub,
  getMyProfile,
  getSessionScorecard,
  listMySessions,
  listScenarios,
} from "../../lib/api";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../lib/supabase/server";

export const metadata = {
  title: "Suggested Resources | WorkSim",
};

export default async function SuggestedResourcesPage() {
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

  if (!session?.access_token) {
    redirect("/");
  }

  const accessToken = session.access_token;
  let profile = null;
  try {
    profile = await getMyProfile(accessToken);
  } catch {
    profile = null;
  }

  if (profile && !profile.selected_track) {
    redirect("/onboarding/track");
  }

  const activeTrack = profile?.selected_track || "swe";
  const [scenarios, sessions, hub] = await Promise.all([
    listScenarios(accessToken, activeTrack).catch(() => []),
    listMySessions(accessToken).catch(() => []),
    getLearningHub(accessToken, activeTrack).catch(() => null),
  ]);

  const scenarioById = Object.fromEntries((scenarios || []).map((s) => [s.id, s]));
  const resourceById = Object.fromEntries((hub?.resources || []).map((r) => [r.id, r]));

  const evaluatedTrackSessions = (sessions || []).filter(
    (s) => s.status === "EVALUATED" && Boolean(scenarioById[s.scenario_id]),
  );

  const scorecardResults = await Promise.allSettled(
    evaluatedTrackSessions.map((s) => getSessionScorecard(accessToken, s.id)),
  );

  const recommendations = [];
  evaluatedTrackSessions.forEach((sess, idx) => {
    const result = scorecardResults[idx];
    if (result.status !== "fulfilled" || !result.value) return;
    const sc = result.value;
    const scenarioTitle = scenarioById[sess.scenario_id]?.title || "Evaluated Simulation";
    for (const resourceId of sc.remediation_resource_ids || []) {
      const resource = resourceById[resourceId];
      recommendations.push({
        key: `${sess.id}-${resourceId}`,
        sessionId: sess.id,
        scenarioTitle,
        sessionScore: Number(sc.overall_score || 0),
        evaluatedAt: sc.created_at || sess.evaluated_at || "",
        resourceId,
        title: resource?.title || `Resource ${resourceId.slice(0, 8)}`,
        dimension: resource?.dimension || "Remediation",
        summary: resource?.summary || "",
        minutes: resource?.estimated_reading_minutes || null,
        sourceUrl: resource?.source_url || "",
      });
    }
  });

  return (
    <SuggestedResourcesView
      userEmail={user.email || ""}
      accessToken={accessToken}
      trackId={activeTrack}
      initialHub={hub}
      initialRecommendations={recommendations}
    />
  );
}
