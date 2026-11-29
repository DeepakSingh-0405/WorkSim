import { AuthForm } from "../../components/AuthForm";

export const metadata = {
  title: "Sign In | WorkSim",
};

export default async function LoginPage({ searchParams }) {
  const params = await searchParams;
  const nextPath = typeof params?.next === "string" && params.next.startsWith("/") ? params.next : "/dashboard";

  return (
    <main id="main-content" className="flex min-h-dvh items-center justify-center px-6 py-12">
      <AuthForm mode="login" nextPath={nextPath} />
    </main>
  );
}
