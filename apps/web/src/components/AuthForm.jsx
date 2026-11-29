"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { createSupabaseBrowserClient, isSupabaseConfigured } from "../lib/supabase/client";

export function AuthForm({ mode = "login", nextPath = "/dashboard" }) {
  const isSignup = mode === "signup";
  const router = useRouter();
  const headingId = useId();
  const emailHintId = useId();
  const passwordHintId = useId();
  const errorId = useId();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [statusMessage, setStatusMessage] = useState("");

  const configured = isSupabaseConfigured();

  async function handleSubmit(event) {
    event.preventDefault();
    if (submitting) return;

    const form = event.currentTarget;
    if (!form.checkValidity()) {
      form.reportValidity();
      const firstInvalid = form.querySelector(":invalid");
      firstInvalid?.focus();
      return;
    }

    const supabase = createSupabaseBrowserClient();
    if (!supabase) {
      setErrorMessage(
        "Supabase is not configured. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY.",
      );
      return;
    }

    setSubmitting(true);
    setErrorMessage("");
    setStatusMessage("");

    try {
      if (isSignup) {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: { full_name: fullName.trim() },
            emailRedirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(nextPath)}`,
          },
        });
        if (error) {
          setErrorMessage(error.message);
          return;
        }
        if (data?.session) {
          router.push(nextPath);
          router.refresh();
          return;
        }
        setStatusMessage("Account created. Check your email to confirm your address before signing in.");
        return;
      }

      const { error } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (error) {
        setErrorMessage(error.message);
        return;
      }
      router.push(nextPath);
      router.refresh();
    } catch {
      setErrorMessage("Authentication request failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section
      aria-labelledby={headingId}
      className="mx-auto w-full max-w-md rounded-lg border border-[var(--surface-border)] bg-[var(--surface-card)] p-6"
    >
      <h1 id={headingId} className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
        {isSignup ? "Create your WorkSim account" : "Sign in to WorkSim"}
      </h1>
      <p className="mt-1 text-sm text-[var(--text-muted)]">
        {isSignup
          ? "Start with a track and complete real workplace simulations."
          : "Resume your track and active simulation sessions."}
      </p>

      {!configured && (
        <p role="alert" className="mt-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
          Supabase client environment variables are not set yet. Populate <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
          <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code> in <code>apps/web/.env.local</code>.
        </p>
      )}

      <form onSubmit={handleSubmit} aria-labelledby={headingId} noValidate className="mt-6 space-y-5">
        {isSignup && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor="auth-full-name" className="text-sm font-medium text-[var(--text-primary)]">
              Full name
            </label>
            <input
              id="auth-full-name"
              name="full_name"
              type="text"
              autoComplete="name"
              enterKeyHint="next"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="min-h-12 rounded-md border border-zinc-400 bg-white px-3 text-base text-[var(--text-primary)]"
            />
          </div>
        )}

        <div className="flex flex-col gap-1.5">
          <label htmlFor="auth-email" className="text-sm font-medium text-[var(--text-primary)]">
            Email address <span aria-hidden="true">*</span>
          </label>
          <span id={emailHintId} className="text-xs text-[var(--text-muted)]">
            Use the email tied to your WorkSim profile.
          </span>
          <input
            id="auth-email"
            name="email"
            type="email"
            required
            autoComplete="email"
            autoCorrect="off"
            autoCapitalize="none"
            spellCheck={false}
            enterKeyHint="next"
            aria-describedby={emailHintId}
            aria-invalid={errorMessage ? "true" : undefined}
            value={email}
            onChange={(e) => {
              setEmail(e.target.value);
              if (errorMessage) setErrorMessage("");
            }}
            className="min-h-12 rounded-md border border-zinc-400 bg-white px-3 text-base text-[var(--text-primary)]"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="auth-password" className="text-sm font-medium text-[var(--text-primary)]">
              Password <span aria-hidden="true">*</span>
            </label>
            <button
              type="button"
              aria-pressed={showPassword}
              aria-label={showPassword ? "Hide password" : "Show password"}
              onClick={() => setShowPassword((prev) => !prev)}
              className="min-h-8 rounded px-2 text-xs font-medium text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
          <span id={passwordHintId} className="text-xs text-[var(--text-muted)]">
            Minimum 8 characters.
          </span>
          <input
            id="auth-password"
            name="password"
            type={showPassword ? "text" : "password"}
            required
            minLength={8}
            autoComplete={isSignup ? "new-password" : "current-password"}
            enterKeyHint="done"
            aria-describedby={passwordHintId}
            aria-invalid={errorMessage ? "true" : undefined}
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              if (errorMessage) setErrorMessage("");
            }}
            className="min-h-12 rounded-md border border-zinc-400 bg-white px-3 text-base text-[var(--text-primary)]"
          />
        </div>

        {errorMessage && (
          <p id={errorId} role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-xs text-red-800">
            {errorMessage}
          </p>
        )}

        {statusMessage && (
          <p role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-900">
            {statusMessage}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="min-h-12 w-full rounded-md bg-[var(--track-accent)] px-4 py-2.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50"
        >
          {submitting ? "Submitting..." : isSignup ? "Create account" : "Sign in"}
        </button>
      </form>

      <p className="mt-5 text-center text-xs text-[var(--text-muted)]">
        {isSignup ? (
          <>
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-[var(--text-primary)] underline underline-offset-4">
              Sign in
            </Link>
          </>
        ) : (
          <>
            Need an account?{" "}
            <Link href="/signup" className="font-medium text-[var(--text-primary)] underline underline-offset-4">
              Create one
            </Link>
          </>
        )}
      </p>
    </section>
  );
}
