"use client";

import {
  BellRing,
  BookOpen,
  Calculator,
  CreditCard,
  Compass,
  Layers,
  LayoutDashboard,
  LineChart,
  Menu,
  ScanSearch,
  Table2,
  Timer,
  UserRound,
  Wallet,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { PLAN_LABEL, useAuth } from "@/components/auth-context";
import { VENUE_OPTIONS, useVenue, type VenueCode } from "@/components/venue-context";
import type { MarketStatus } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { useNow, usePoll } from "@/lib/use-poll";
import { cn } from "@/lib/utils";

type NavItem = { href: string; label: string; hint: string; icon: LucideIcon; badge?: string };

export const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Overview",
    items: [{ href: "/", label: "Dashboard", hint: "What's happening now", icon: LayoutDashboard }],
  },
  {
    title: "Find opportunities",
    items: [
      { href: "/scanner", label: "Cross Scanner", hint: "Same option, two prices", icon: ScanSearch },
      { href: "/strategies", label: "Strategy Scanner", hint: "Mispriced combinations", icon: Layers },
    ],
  },
  {
    title: "Analyse",
    items: [
      { href: "/persistence", label: "Persistence", hint: "How long edges last", icon: Timer },
      { href: "/chain", label: "Option Chain", hint: "Prices, greeks, IV smile", icon: Table2 },
      { href: "/forwards", label: "Synthetic Forwards", hint: "Forward & basis curve", icon: LineChart },
    ],
  },
  {
    title: "Practise",
    items: [
      { href: "/trade", label: "Order Book & Trade", hint: "Live depth · order per exchange", icon: BookOpen },
      { href: "/paper", label: "Paper Trading", hint: "Virtual 5,000 USDT", icon: Wallet },
    ],
  },
  {
    title: "Account",
    items: [
      { href: "/pricing", label: "Plans & Pricing", hint: "Free · Pro · Elite", icon: CreditCard },
      { href: "/alerts", label: "Alerts", hint: "Telegram when an edge appears", icon: BellRing, badge: "Elite" },
      { href: "/account", label: "Your account", hint: "Plan, billing, password", icon: UserRound },
    ],
  },
  {
    title: "Learn",
    items: [
      { href: "/guide", label: "Guide", hint: "How the platform works", icon: Compass },
      { href: "/methodology", label: "Fees & Methodology", hint: "Every formula", icon: Calculator },
    ],
  },
];

const ALL_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2.5" aria-label="Arbitrage Intelligence home">
      <span className="from-brand to-series-delta flex size-8 items-center justify-center rounded-lg bg-gradient-to-br shadow-lg shadow-black/40">
        <svg viewBox="0 0 24 24" className="size-4.5 text-white" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden>
          <path d="M4 16l5-5 4 4 7-8" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M15 7h5v5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      <span className="leading-tight">
        <span className="block text-sm font-semibold tracking-tight">Arbitrage Intelligence</span>
        <span className="text-muted-foreground block text-[11px]">BTC · ETH · XAUT options</span>
      </span>
    </Link>
  );
}

function NavList({ pathname, onNavigate }: { pathname: string; onNavigate?: () => void }) {
  return (
    <nav className="flex-1 space-y-5 overflow-y-auto p-3" aria-label="Main">
      {NAV_GROUPS.map((g) => (
        <div key={g.title}>
          <div className="text-muted-foreground/70 mb-1.5 px-3 text-[10px] font-semibold tracking-widest uppercase">{g.title}</div>
          <div className="space-y-0.5">
            {g.items.map((n) => {
              const active = isActive(pathname, n.href);
              const Icon = n.icon;
              return (
                <Link
                  key={n.href}
                  href={n.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "group relative flex items-center gap-3 rounded-lg px-3 py-2 transition-colors",
                    active ? "bg-brand-soft text-foreground" : "text-muted-foreground hover:text-foreground hover:bg-white/[0.04]",
                  )}
                >
                  {active && <span aria-hidden className="bg-brand absolute inset-y-2 left-0 w-0.5 rounded-full" />}
                  <Icon className={cn("size-4 shrink-0", active ? "text-brand" : "opacity-80")} aria-hidden />
                  <span className="min-w-0">
                    <span className="flex items-center gap-1.5 text-sm font-medium">
                      {n.label}
                      {n.badge && <span className="bg-brand-soft text-brand rounded px-1 text-[9px] font-semibold uppercase">{n.badge}</span>}
                    </span>
                    <span className="block truncate text-[11px] opacity-70">{n.hint}</span>
                  </span>
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

/** Live-data pill: green when both feeds updated recently. */
function LiveStatus() {
  const now = useNow(5000);
  const { venue } = useVenue();
  const status = usePoll<MarketStatus>("/api/v1/market/status", 10_000);
  const s = status.data;
  const down = s?.sources.filter((x) => !!x.last_error && (!x.last_success || (x.last_error_at ?? "") > x.last_success)) ?? [];
  const tone = status.error ? "loss" : !s ? "muted" : down.length ? "warn" : "profit";
  const label = status.error
    ? "Backend offline"
    : !s
      ? "Connecting…"
      : down.length
        ? `${down.map((d) => (d.source === "bybit" ? venue.name : "Delta")).join(", ")} feed delayed`
        : `Live · ${timeAgo(s.generated_at, now)}`;
  return (
    <span
      className="bg-card inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-xs whitespace-nowrap"
      title={s ? `${s.quotes} quotes · ${s.matched_pairs} matched pairs · scan every ${s.scan_interval_s}s` : undefined}
    >
      <span
        aria-hidden
        className={cn(
          "size-2 rounded-full",
          tone === "profit" && "bg-profit animate-pulse",
          tone === "warn" && "bg-warn",
          tone === "loss" && "bg-loss",
          tone === "muted" && "bg-muted-foreground",
        )}
      />
      <span className={cn(tone === "loss" && "text-loss", tone === "warn" && "text-warn")}>{label}</span>
    </span>
  );
}

function VenueSelect({ id, compact }: { id: string; compact?: boolean }) {
  const { venue, setVenue } = useVenue();
  return (
    <label className="flex items-center gap-2" htmlFor={id}>
      {!compact && <span className="text-muted-foreground hidden text-xs xl:inline">Compare Delta with</span>}
      <select
        id={id}
        aria-label="Compare Delta Exchange India with"
        className="control h-9"
        value={venue.code}
        onChange={(e) => setVenue(e.target.value as VenueCode)}
      >
        {VENUE_OPTIONS.map((v) => (
          <option key={v.code} value={v.code}>
            {v.name} · {v.confidence} confidence
          </option>
        ))}
      </select>
    </label>
  );
}

/** Log in button, or the signed-in user's plan badge linking to the account page. */
function UserMenu() {
  const { me, loading } = useAuth();
  if (loading) return null;
  const user = me?.user;
  if (!user) {
    return (
      <Link href="/login" className="btn btn-primary">
        Log in
      </Link>
    );
  }
  return (
    <Link href="/account" className="btn btn-secondary max-w-56" title={user.email}>
      <UserRound aria-hidden />
      <span className="hidden truncate xl:inline">{user.email}</span>
      <span className="bg-brand-soft text-brand rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase">{PLAN_LABEL[user.plan]}</span>
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { venue } = useVenue();
  const [menuOpen, setMenuOpen] = useState(false);
  const current = ALL_ITEMS.find((i) => isActive(pathname, i.href));

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  const footer = (
    <div className="border-t p-4 text-[11px] leading-snug">
      <p className="text-muted-foreground">
        <span className="text-series-venue">●</span> {venue.name} prices = shared options order book ({venue.confidence} evidence).{" "}
        <span className="text-series-delta">●</span> Delta Exchange India is a direct feed.
      </p>
      <p className="text-muted-foreground/80 mt-2">Analytics only · no orders placed · not investment advice.</p>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="bg-brand-strong sr-only z-50 rounded-md px-3 py-2 text-white focus:not-sr-only focus:fixed focus:top-2 focus:left-2">
        Skip to content
      </a>

      <aside className="bg-card/80 sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r backdrop-blur lg:flex">
        <div className="border-b px-4 py-4">
          <Logo />
        </div>
        <NavList pathname={pathname} />
        {footer}
      </aside>

      {menuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button type="button" aria-label="Close menu" className="absolute inset-0 bg-black/60" onClick={() => setMenuOpen(false)} />
          <div className="bg-card relative flex h-full w-72 flex-col border-r shadow-2xl">
            <div className="flex items-center justify-between border-b px-4 py-4">
              <Logo />
              <button type="button" className="btn btn-ghost px-2" onClick={() => setMenuOpen(false)} aria-label="Close menu">
                <X />
              </button>
            </div>
            <div className="border-b p-3">
              <VenueSelect id="venue-select-mobile" compact />
            </div>
            <NavList pathname={pathname} onNavigate={() => setMenuOpen(false)} />
            {footer}
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <div className="bg-background/80 sticky top-0 z-40 flex h-14 items-center gap-3 border-b px-4 backdrop-blur lg:px-6">
          <button type="button" className="btn btn-ghost px-2 lg:hidden" onClick={() => setMenuOpen(true)} aria-label="Open menu">
            <Menu />
          </button>
          <div className="text-muted-foreground flex min-w-0 items-center gap-2 text-sm">
            <span className="hidden sm:inline">Arbitrage Intelligence</span>
            {current && (
              <>
                <span className="hidden opacity-40 sm:inline">/</span>
                <span className="text-foreground truncate font-medium">{current.label}</span>
              </>
            )}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <div className="hidden md:block">
              <VenueSelect id="venue-select" />
            </div>
            <LiveStatus />
<UserMenu />
          </div>
        </div>
        <main id="main" className="mx-auto w-full max-w-[1600px] min-w-0 flex-1 px-4 py-6 lg:px-6">
          {children}
        </main>
      </div>
    </div>
  );
}
