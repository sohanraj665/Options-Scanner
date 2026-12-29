"use client";

// Who is signed in, their plan and what it unlocks. The session itself is an httpOnly cookie
// the API sets; this only asks GET /api/v1/auth/me.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { getJson, type Me } from "@/lib/api";
import { PAPER_STORAGE_KEY, postJson } from "@/lib/paper";

type AuthCtx = {
  me: Me | null;
  loading: boolean;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<Me>;
  signup: (email: string, password: string) => Promise<Me>;
  logout: () => Promise<void>;
};

const Ctx = createContext<AuthCtx | null>(null);

/** After login the account's own paper wallet becomes this browser's wallet. */
function adoptPaperWallet(me: Me) {
  const id = me.user?.paper_account_id;
  if (id && typeof window !== "undefined") window.localStorage.setItem(PAPER_STORAGE_KEY, id);
}

function browserPaperId(): string | null {
  return typeof window === "undefined" ? null : window.localStorage.getItem(PAPER_STORAGE_KEY);
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      setMe(await getJson<Me>("/api/v1/auth/me"));
    } catch {
      setMe(null); // backend offline: pages show their own errors
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    getJson<Me>("/api/v1/auth/me")
      .then((m) => alive && setMe(m))
      .catch(() => alive && setMe(null))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const enter = useCallback(async (path: string, email: string, password: string) => {
    const out = await postJson<Me>(path, { email, password, paper_account_id: browserPaperId() });
    adoptPaperWallet(out);
    setMe(out);
    return out;
  }, []);

  const value = useMemo<AuthCtx>(
    () => ({
      me,
      loading,
      refresh,
      login: (e, p) => enter("/api/v1/auth/login", e, p),
      signup: (e, p) => enter("/api/v1/auth/signup", e, p),
      logout: async () => {
        await postJson("/api/v1/auth/logout");
        await refresh();
      },
    }),
    [me, loading, refresh, enter],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export const PLAN_LABEL = { free: "Free", pro: "Pro", elite: "Elite" } as const;
