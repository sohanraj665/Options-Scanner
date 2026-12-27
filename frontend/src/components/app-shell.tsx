"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { VENUE_OPTIONS, useVenue, type VenueCode } from "@/components/venue-context";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Dashboard", hint: "Overview & health" },
  { href: "/scanner", label: "Cross Scanner", hint: "Delta vs Indian venue" },
  { href: "/persistence", label: "Persistence", hint: "How long edges last" },
  { href: "/paper", label: "Paper Trading", hint: "Virtual ₹2 lakh, simulated" },
  { href: "/strategies", label: "Strategy Scanner", hint: "Boxes, flies, synthetics" },
  { href: "/chain", label: "Option Chain", hint: "Greeks & IV smile" },
  { href: "/forwards", label: "Synthetic Forwards", hint: "Basis term structure" },
  { href: "/methodology", label: "Fees & Methodology", hint: "Every formula" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { venue, setVenue } = useVenue();

  return (
    <div className="flex min-h-screen">
      <aside className="bg-card sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r lg:flex">
        <div className="border-b px-4 py-4">
          <div className="text-sm font-semibold tracking-tight">Arbitrage Intelligence</div>
          <div className="text-muted-foreground text-[11px]">BTC · ETH · XAUT options</div>
        </div>
        <nav className="flex-1 space-y-0.5 p-2" aria-label="Main">
          {NAV.map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "block rounded-md px-3 py-2 transition-colors",
                  active ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-white/5 hover:text-foreground",
                )}
              >
                <div className="text-sm font-medium">{n.label}</div>
                <div className="text-[11px] opacity-70">{n.hint}</div>
              </Link>
            );
          })}
        </nav>
        <div className="space-y-2 border-t p-3">
          <label className="field-label block" htmlFor="venue-select">
            Compare Delta with
          </label>
          <select
            id="venue-select"
            className="control w-full"
            value={venue.code}
            onChange={(e) => setVenue(e.target.value as VenueCode)}
          >
            {VENUE_OPTIONS.map((v) => (
              <option key={v.code} value={v.code}>
                {v.name} ({v.confidence} confidence)
              </option>
            ))}
          </select>
          <p className="text-muted-foreground text-[11px] leading-snug">
            {venue.name} prices = Bybit order book (evidence: {venue.confidence}). Delta Exchange India is a direct
            feed.
          </p>
          <p className="text-muted-foreground border-t pt-2 text-[11px]">
            Analytics only · public data · no order execution · paper trades are simulated
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* compact nav for small screens */}
        <div className="bg-card flex items-center gap-2 overflow-x-auto border-b px-3 py-2 lg:hidden">
          {NAV.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              className={cn(
                "rounded px-2 py-1 text-xs whitespace-nowrap",
                (n.href === "/" ? pathname === "/" : pathname.startsWith(n.href)) ? "bg-secondary" : "text-muted-foreground",
              )}
            >
              {n.label}
            </Link>
          ))}
          <select
            aria-label="Compare Delta with"
            className="control ml-auto h-7 text-xs"
            value={venue.code}
            onChange={(e) => setVenue(e.target.value as VenueCode)}
          >
            {VENUE_OPTIONS.map((v) => (
              <option key={v.code} value={v.code}>
                {v.name}
              </option>
            ))}
          </select>
        </div>
        <main className="min-w-0 flex-1 px-4 py-5 lg:px-6">{children}</main>
      </div>
    </div>
  );
}
