import type { Metadata } from "next";

import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/components/auth-context";
import { VenueProvider } from "@/components/venue-context";
import "./globals.css";

export const metadata: Metadata = {
  title: "Crypto Arbitrage Intelligence",
  description: "Analytics-only crypto options arbitrage platform (BTC, ETH, XAUT)",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">
        <AuthProvider>
          <VenueProvider>
            <AppShell>{children}</AppShell>
          </VenueProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
