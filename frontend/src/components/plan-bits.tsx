"use client";

// Plan-related UI: what a plan includes, the Free banner on scanners and the upgrade notice
// shown instead of an error when the API answers 402 "upgrade_required:<plan>: ...".

import { Check, Clock, Lock, Sparkles, X } from "lucide-react";
import Link from "next/link";

import { PLAN_LABEL, useAuth } from "@/components/auth-context";
import type { Entitlements, Plan, PlanView } from "@/lib/api";

function Feature({ on, children }: { on: boolean; children: React.ReactNode }) {
  return (
    <li className="flex items-center gap-2 text-sm">
      {on ? (
        <Check className="text-profit size-4 shrink-0" aria-label="Included" />
      ) : (
        <X className="text-muted-foreground size-4 shrink-0" aria-label="Not included" />
      )}
      <span className={on ? undefined : "text-muted-foreground"}>{children}</span>
    </li>
  );
}

export function PlanFeatures({ e }: { e: Entitlements }) {
  return (
    <ul className="space-y-1.5">
      <Feature on={e.scanner_delay_s === 0}>
        {e.scanner_delay_s === 0 ? "Live scanners (no delay)" : `Scanners delayed by ${e.scanner_delay_s} s`}
      </Feature>
      <Feature on={e.assets === null}>{e.assets === null ? "BTC, ETH and XAUT" : `${e.assets.join(", ")} only`}</Feature>
      <Feature on={e.order_books}>Live order books, single-exchange paper orders, all-in costs</Feature>
      <Feature on={e.alerts}>Telegram alerts{e.alerts ? ` (up to ${e.max_alert_rules} rules)` : ""}</Feature>
      <Feature on>Paper trading with a virtual 5,000 USDT wallet</Feature>
    </ul>
  );
}

/** Parses "upgrade_required:pro: Live order books ... is part of the Pro plan" (anywhere in the text). */
export function parseUpgrade(raw: string | null | undefined): { plan: Plan; text: string } | null {
  const m = raw?.match(/upgrade_required:(pro|elite):\s*(.*)$/);
  return m ? { plan: m[1] as Plan, text: m[2] } : null;
}

function UpgradeLinks({ plan }: { plan: Plan }) {
  const { me } = useAuth();
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <Link className="btn btn-primary" href="/pricing">
        <Sparkles aria-hidden /> See {PLAN_LABEL[plan]} plan
      </Link>
      {!me?.user && (
        <Link className="btn btn-secondary" href="/login">
          Log in
        </Link>
      )}
    </div>
  );
}

export function UpgradeNotice({ raw }: { raw: string }) {
  const up = parseUpgrade(raw);
  if (!up) return null;
  return (
    <div role="status" className="border-brand/40 bg-brand-soft mb-4 flex gap-3 rounded-xl border px-4 py-3 text-sm">
      <Lock className="text-brand mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0">
        <div className="font-medium">Upgrade to {PLAN_LABEL[up.plan]} to unlock this</div>
        <div className="text-muted-foreground text-xs">{up.text}.</div>
        <UpgradeLinks plan={up.plan} />
      </div>
    </div>
  );
}

/** Free plan on a scanner: delayed prices, other assets locked. Renders nothing on paid plans. */
export function PlanBanner({ view }: { view: PlanView | null | undefined }) {
  if (!view || (view.delayed_s === 0 && view.locked_assets.length === 0)) return null;
  return (
    <div role="status" className="border-brand/40 bg-brand-soft mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border px-4 py-3 text-sm">
      <span className="flex items-center gap-2 font-medium">
        <Clock className="text-brand size-4" aria-hidden />
        Free plan: prices delayed {view.delayed_s} s
        {view.locked_assets.length > 0 && ` · ${view.locked_assets.join(", ")} locked`}
      </span>
      <span className="text-muted-foreground text-xs">Pro shows live prices for every asset, plus order books and all-in costs.</span>
      <Link className="btn btn-primary ml-auto" href="/pricing">
        <Sparkles aria-hidden /> Upgrade
      </Link>
    </div>
  );
}
