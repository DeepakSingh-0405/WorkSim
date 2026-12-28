import { redirect } from "next/navigation";
import { AuthForm } from "../../components/AuthForm";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../lib/supabase/server";

export const metadata = {
  title: "Create Account | WorkSim",
};

export default async function SignupPage() {
  if (isSupabaseConfigured()) {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (user) {
      redirect("/dashboard");
    }
  }

  return (
    <main id="main-content" className="flex min-h-dvh items-center justify-center bg-black px-6 py-12">
      <AuthForm mode="signup" nextPath="/onboarding/track" />
    </main>
  );
}
