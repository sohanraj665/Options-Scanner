"use client";

import { KeyRound, LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PLAN_LABEL, useAuth } from "@/components/auth-context";
import { PlanFeatures } from "@/components/plan-bits";
import { Field, PageHeader, Section } from "@/components/ui-bits";
import { utcDateTime } from "@/lib/format";
import { postJson } from "@/lib/paper";
import { usePoll } from "@/lib/use-poll";

function PasswordForm() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await postJson("/api/v1/auth/password", { current_password: current, new_password: next });
      setMsg({ ok: true, text: "Password changed." });
      setCurrent("");
      setNext("");
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="grid max-w-md gap-3" onSubmit={submit}>
      <Field label="Current password" htmlFor="pw-current">
        <input id="pw-current" type="password" autoComplete="current-password" className="control h-9" value={current} onChange={(e) => setCurrent(e.target.value)} />
      </Field>
      <Field label="New password (8+ characters)" htmlFor="pw-new">
        <input id="pw-new" type="password" autoComplete="new-password" className="control h-9" value={next} onChange={(e) => setNext(e.target.value)} />
      </Field>
      {msg && (
        <p role="status" className={msg.ok ? "text-profit text-sm" : "text-loss text-sm"}>
          {msg.text}
        </p>
      )}
      <div>
        <button type="submit" className="btn btn-secondary" disabled={busy || !current || next.length < 8}>
          <KeyRound aria-hidden /> Change password
        </button>
      </div>
    </form>
  );
}

type Sub = {
  id: number;
  created_at: string;
  plan: string;
  period: string;
  status: string;
  amount_inr: number;
  period_start: string | null;
  period_end: string | null;
  razorpay_payment_id: string | null;
  note: string | null;
};

function Billing() {
  const subs = usePoll<Sub[]>("/api/v1/billing/subscriptions", 60_000);
  const rows = subs.data ?? [];
  if (subs.error) return <p className="text-loss text-sm">Could not load billing history.</p>;
  if (!rows.length) {
    return (
      <p className="text-muted-foreground text-sm">
        No payments yet. <Link className="text-brand hover:underline" href="/pricing">See plans</Link>
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-muted-foreground text-left text-xs">
          <tr>
            <th className="py-1 pr-3 font-medium">Plan</th>
            <th className="py-1 pr-3 font-medium">Paid</th>
            <th className="py-1 pr-3 font-medium">From</th>
            <th className="py-1 pr-3 font-medium">Until</th>
            <th className="py-1 font-medium">Reference</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.id} className="border-t">
              <td className="py-1.5 pr-3 whitespace-nowrap capitalize">{s.plan} · {s.period}</td>
              <td className="py-1.5 pr-3 tabular-nums whitespace-nowrap">₹{s.amount_inr.toLocaleString("en-IN")}</td>
              <td className="py-1.5 pr-3 whitespace-nowrap">{utcDateTime(s.period_start)}</td>
              <td className="py-1.5 pr-3 whitespace-nowrap">{utcDateTime(s.period_end)}</td>
              <td className="text-muted-foreground py-1.5 font-mono text-xs">{s.razorpay_payment_id ?? s.note ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AccountPage() {
  const { me, loading, logout } = useAuth();
  const router = useRouter();
  const user = me?.user;

  if (loading) return <p className="text-muted-foreground text-sm">Loading…</p>;
  if (!user) {
    return (
      <div className="mx-auto mt-10 max-w-md text-center">
        <UserRound className="text-muted-foreground mx-auto size-10" aria-hidden />
        <h1 className="mt-3 text-xl font-semibold">You are not logged in</h1>
        <p className="text-muted-foreground mt-1 text-sm">Log in to see your plan, billing and alerts.</p>
        <div className="mt-4 flex justify-center gap-2">
          <Link className="btn btn-primary" href="/login">Log in</Link>
          <Link className="btn btn-secondary" href="/signup">Create a free account</Link>
        </div>
      </div>
    );
  }

  return (
    <>
      <PageHeader title="Your account" subtitle={user.email} icon={UserRound}>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={async () => {
            await logout();
            router.push("/");
          }}
        >
          <LogOut aria-hidden /> Log out
        </button>
      </PageHeader>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title={`Plan: ${PLAN_LABEL[user.plan]}`} bodyClassName="p-4">
          <p className="text-muted-foreground mb-3 text-sm">
            {user.plan === "free"
              ? "You are on the free plan."
              : `Active until ${utcDateTime(user.plan_until)}. Renewing adds time after this date.`}
            {!me.plans_enforced && " Plans are not enforced on this server yet, so every feature is open."}
          </p>
          <PlanFeatures e={me.entitlements} />
          <Link className="btn btn-primary mt-4" href="/pricing">
            {user.plan === "free" ? "Upgrade" : "Extend or change plan"}
          </Link>
        </Section>
        <Section title="Billing history" bodyClassName="p-4" className="lg:col-span-2">
          <Billing />
        </Section>
        <Section title="Password" bodyClassName="p-4">
          <PasswordForm />
        </Section>
      </div>
    </>
  );
}
