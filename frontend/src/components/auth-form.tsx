"use client";

import { LogIn, UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/auth-context";
import { Field } from "@/components/ui-bits";

/** Only same-site paths: never send the user to another origin after login. */
function safeNext(raw: string | null): string {
  return raw && raw.startsWith("/") && !raw.startsWith("//") ? raw : "/account";
}

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const { login, signup } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isSignup = mode === "signup";
  const next = safeNext(params.get("next"));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (isSignup && password.length < 8) {
      setError("Use at least 8 characters for the password.");
      return;
    }
    setBusy(true);
    try {
      await (isSignup ? signup(email, password) : login(email, password));
      router.push(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto mt-8 w-full max-w-sm">
      <div className="bg-card rounded-xl border p-6 shadow-sm">
        <h1 className="text-xl font-semibold tracking-tight">{isSignup ? "Create your account" : "Log in"}</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          {isSignup
            ? "Free to start. Your paper wallet in this browser moves to your account."
            : "Welcome back. Your plan and paper wallet follow you to any device."}
        </p>
        <form className="mt-5 space-y-4" onSubmit={submit} noValidate>
          <Field label="Email" htmlFor="auth-email">
            <input
              id="auth-email"
              type="email"
              autoComplete="email"
              required
              className="control h-10"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Field label="Password" htmlFor="auth-password">
            <input
              id="auth-password"
              type="password"
              autoComplete={isSignup ? "new-password" : "current-password"}
              required
              minLength={isSignup ? 8 : undefined}
              className="control h-10"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          {isSignup && <p className="text-muted-foreground -mt-2 text-xs">At least 8 characters.</p>}
          {error && (
            <p role="alert" className="text-loss text-sm">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary h-10 w-full justify-center" disabled={busy || !email || !password}>
            {isSignup ? <UserPlus aria-hidden /> : <LogIn aria-hidden />}
            {busy ? "Please wait…" : isSignup ? "Create account" : "Log in"}
          </button>
        </form>
        <p className="text-muted-foreground mt-5 text-center text-sm">
          {isSignup ? "Already have an account? " : "New here? "}
          <Link className="text-brand hover:underline" href={`${isSignup ? "/login" : "/signup"}${next !== "/account" ? `?next=${encodeURIComponent(next)}` : ""}`}>
            {isSignup ? "Log in" : "Create a free account"}
          </Link>
        </p>
      </div>
      <p className="text-muted-foreground/80 mt-4 text-center text-xs">
        We only store your email and a salted password hash. No exchange API keys, ever.
      </p>
    </div>
  );
}
