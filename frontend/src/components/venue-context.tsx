"use client";

import { createContext, useContext, useMemo, useState } from "react";

export type VenueCode = "coinswitch" | "shark_exchange" | "coindcx";

export type VenueOption = {
  code: VenueCode;
  name: string;
  confidence: "high" | "medium";
  assets: string[];
};

// Bybit-backed Indian venues. Prices are Bybit's book; the label is the venue the user trades on.
export const VENUE_OPTIONS: VenueOption[] = [
  { code: "coinswitch", name: "CoinSwitch", confidence: "high", assets: ["BTC", "ETH", "XAUT"] },
  { code: "shark_exchange", name: "Shark Exchange", confidence: "medium", assets: ["BTC", "ETH"] },
  { code: "coindcx", name: "CoinDCX", confidence: "medium", assets: ["BTC", "ETH", "XAUT"] },
];

type Ctx = { venue: VenueOption; setVenue: (c: VenueCode) => void };
const VenueCtx = createContext<Ctx | null>(null);

export function VenueProvider({ children }: { children: React.ReactNode }) {
  const [code, setCode] = useState<VenueCode>("coinswitch");
  const value = useMemo<Ctx>(
    () => ({ venue: VENUE_OPTIONS.find((v) => v.code === code) ?? VENUE_OPTIONS[0], setVenue: setCode }),
    [code],
  );
  return <VenueCtx.Provider value={value}>{children}</VenueCtx.Provider>;
}

export function useVenue(): Ctx {
  const ctx = useContext(VenueCtx);
  if (!ctx) throw new Error("useVenue must be used inside VenueProvider");
  return ctx;
}
