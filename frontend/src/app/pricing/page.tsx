"use client";

import { Check, CreditCard, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { PLAN_LABEL, useAuth } from "@/components/auth-context";
import { ErrorBanner, PageHeader, Segmented } from "@/components/ui-bits";
import type { Plan } from "@/lib/api";
import { postJson } from "@/lib/paper";
import { usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

type Period = "monthly" | "yearly";
type Pricing = {
  currency: string;
  prices: { plan: "pro" | "elite"; period: Period; amount_inr: number; days: number }[];
  payments_enabled: boolean;
  plans_enforced: boolean;
  free_delay_s: number;
  free_assets: string[];
};
type Checkout = {
  key_id: string;
  order_id: string;
  amount_paise: number;
  currency: string;
  plan: string;
  period: string;
  email: string;
  description: string;
};
type RazorpayResponse = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
type RazorpayCtor = new (options: Record<string, unknown>) => { open: () => void; on: (e: string, cb: (r: unknown) => void) => void };

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

const FEATURES: Record<Plan, string[]> = {
  free: ["Scanners delayed by 60 s", "BTC only", "Paper trading with Cross Scanner pairs", "Guide and methodology"],
  pro: [
    "Live Cross and Strategy scanners",
    "BTC, ETH and XAUT",
    "Live order books on every exchange",
    "Single-exchange paper orders, limit orders, leverage",
    "All-in costs and net ROI",
  ],
  elite: ["Everything in Pro", "Telegram alerts when an edge appears", "Up to 20 alert rules with your own filters"],
};

/** Loads Razorpay's Checkout script once, on demand. */
function loadRazorpay(): Promise<RazorpayCtor> {
  const w = window as unknown as { Razorpay?: RazorpayCtor };
  if (w.Razorpay) return Promise.resolve(w.Razorpay);
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://checkout.razorpay.com/v1/checkout.js";
    s.onload = () => (w.Razorpay ? resolve(w.Razorpay) : reject(new Error("Razorpay did not load")));
    s.onerror = () => reject(new Error("Could not load Razorpay Checkout. Check your connection or ad blocker."));
    document.body.appendChild(s);
  });
}

export default function PricingPage() {
  const { me, refresh } = useAuth();
  const router = useRouter();
  const pricing = usePoll<Pricing>("/api/v1/billing/pricing", 300_000);
  const [period, setPeriod] = useState<Period>("monthly");
  const [busy, setBusy] = useState<Plan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const p = pricing.data;
  const current = me?.user?.plan ?? "free";

  async function buy(plan: "pro" | "elite") {
    setError(null);
    setDone(null);
    if (!me?.user) {
      router.push("/signup?next=/pricing");
      return;
    }
    setBusy(plan);
    try {
      const [Razorpay, order] = await Promise.all([loadRazorpay(), postJson<Checkout>("/api/v1/billing/checkout", { plan, period })]);
      const rzp = new Razorpay({
        key: order.key_id,
        order_id: order.order_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: "Arbitrage Intelligence",
        description: order.description,
        prefill: { email: order.email },
        theme: { color: "#8b7cf6" },
        modal: { ondismiss: () => setBusy(null) },
        handler: async (r: RazorpayResponse) => {
          try {
            await postJson("/api/v1/billing/verify", r);
            await refresh();
            setDone(`${PLAN_LABEL[plan]} is active. Thank you!`);
          } catch (e) {
            setError(e instanceof Error ? e.message : String(e));
          } finally {
            setBusy(null);
          }
        },
      });
      rzp.on("payment.failed", () => {
        setError("The payment did not go through. No money was taken for this attempt; you can try again.");
        setBusy(null);
      });
      rzp.open();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(null);
    }
  }

  const price = (plan: "pro" | "elite") => p?.prices.find((x) => x.plan === plan && x.period === period);

  return (
    <>
      <PageHeader
        title="Plans & Pricing"
        subtitle="Start free. Upgrade for live prices on every asset, order books, all-in costs and Telegram alerts. Prices in Indian rupees, paid securely through Razorpay (UPI, cards, net banking)."
        icon={CreditCard}
      >
        <Segmented
          label="Billing period"
          value={period}
          onChange={setPeriod}
          options={[
            { value: "monthly", label: "Monthly" },
            { value: "yearly", label: "Yearly · 2 months free" },
          ]}
        />
      </PageHeader>

      <ErrorBanner error={pricing.error ?? error} />
      {done && (
        <div role="status" className="border-profit/40 bg-profit/10 mb-4 rounded-xl border px-4 py-3 text-sm font-medium">
          {done}{" "}
          <Link className="text-brand hover:underline" href="/account">
            See your account
          </Link>
        </div>
      )}
      {p && !p.payments_enabled && (
        <p className="text-muted-foreground mb-4 text-sm">Online payments are not switched on for this server yet.</p>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        {(["free", "pro", "elite"] as Plan[]).map((plan) => {
          const pr = plan === "free" ? null : price(plan);
          const highlight = plan === "pro";
          const isCurrent = current === plan;
          return (
            <section key={plan} className={cn("surface flex flex-col p-5", highlight && "border-brand/60 ring-brand/30 ring-1")}>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold">{PLAN_LABEL[plan]}</h2>
                {highlight && <span className="bg-brand-soft text-brand rounded px-2 py-0.5 text-[10px] font-semibold uppercase">Most popular</span>}
              </div>
              <div className="mt-3 flex items-baseline gap-1">
                <span className="text-3xl font-semibold tabular-nums">₹{plan === "free" ? 0 : pr ? inr.format(pr.amount_inr) : "—"}</span>
                <span className="text-muted-foreground text-sm">{plan === "free" ? "forever" : period === "monthly" ? "/ month" : "/ year"}</span>
              </div>
              {pr && period === "yearly" && (
                <p className="text-muted-foreground mt-1 text-xs">= ₹{inr.format(Math.round(pr.amount_inr / 12))} a month, billed yearly</p>
              )}
              <ul className="mt-4 flex-1 space-y-2">
                {FEATURES[plan].map((f) => (
                  <li key={f} className="flex gap-2 text-sm">
                    <Check className="text-profit mt-0.5 size-4 shrink-0" aria-hidden />
                    {f}
                  </li>
                ))}
              </ul>
              <div className="mt-5">
                {plan === "free" ? (
                  me?.user ? (
                    <span className="text-muted-foreground text-sm">{isCurrent ? "Your current plan" : "Included with every account"}</span>
                  ) : (
                    <Link className="btn btn-secondary w-full justify-center" href="/signup">
                      Create a free account
                    </Link>
                  )
                ) : (
                  <button
                    type="button"
                    className={cn("btn w-full justify-center", highlight ? "btn-primary" : "btn-secondary")}
                    disabled={busy !== null || !p?.payments_enabled}
                    onClick={() => buy(plan)}
                  >
                    {busy === plan ? "Opening payment…" : isCurrent ? `Extend ${PLAN_LABEL[plan]}` : `Get ${PLAN_LABEL[plan]}`}
                  </button>
                )}
              </div>
            </section>
          );
        })}
      </div>

      <p className="text-muted-foreground mt-5 flex items-start gap-2 text-xs leading-relaxed">
        <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
        Payments are handled by Razorpay; we never see your card or UPI details. Each payment buys a fixed period (30 or 365 days) with no auto-renewal;
        buying again adds time after your current period ends. This is an analytics and education tool: it does not place orders on any exchange and
        is not investment advice.
      </p>
    </>
  );
}
