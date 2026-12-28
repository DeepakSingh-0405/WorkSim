import { redirect } from "next/navigation";
import { AuthForm } from "../../components/AuthForm";
import { createSupabaseServerClient, isSupabaseConfigured } from "../../lib/supabase/server";

export const metadata = {
  title: "Sign In | WorkSim",
};

export default async function LoginPage({ searchParams }) {
  const params = await searchParams;
  const nextPath =
    typeof params?.next === "string" && params.next.startsWith("/") ? params.next : "/dashboard";

  if (isSupabaseConfigured()) {
    const supabase = await createSupabaseServerClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    if (user) {
      redirect(nextPath);
    }
  }

  return (
    <main id="main-content" className="flex min-h-dvh items-center justify-center bg-black px-6 py-12">
      <AuthForm mode="login" nextPath={nextPath} />
    </main>
  );
}
