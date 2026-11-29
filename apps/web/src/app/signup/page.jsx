import { AuthForm } from "../../components/AuthForm";

export const metadata = {
  title: "Create Account | WorkSim",
};

export default function SignupPage() {
  return (
    <main id="main-content" className="flex min-h-dvh items-center justify-center px-6 py-12">
      <AuthForm mode="signup" nextPath="/dashboard" />
    </main>
  );
}
