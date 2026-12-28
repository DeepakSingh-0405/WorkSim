import { redirect } from "next/navigation";
import { LandingView } from "../components/LandingView";
import { createSupabaseServerClient, isSupabaseConfigured } from "../lib/supabase/server";

export default async function HomePage() {
  if (isSupabaseConfigured()) {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (user) {
      redirect("/dashboard");
    }
  }

  return <LandingView />;
}
