"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE_URL, fetchReadiness, type ReadinessResponse } from "@/lib/api";

const REFRESH_MS = 15_000;

export function SystemStatus() {
  const [data, setData] = useState<ReadinessResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      fetchReadiness()
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : String(e)));
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const components = data?.components ?? {};

  return (
    <div className="grid gap-4 sm:grid-cols-3">
      <Card>
        <CardHeader>
          <CardTitle>Backend API</CardTitle>
          <CardDescription className="break-all">{API_BASE_URL || "Same site (proxied to the backend)"}</CardDescription>
        </CardHeader>
        <CardContent>
          {error ? (
            <Badge variant="destructive">unreachable</Badge>
          ) : data ? (
            <Badge variant={data.status === "ok" ? "success" : "warning"}>{data.status}</Badge>
          ) : (
            <Badge variant="secondary">checking…</Badge>
          )}
          {error && <p className="text-muted-foreground mt-2 text-xs">{error}</p>}
        </CardContent>
      </Card>

      {(["database", "redis"] as const).map((name) => {
        const c = components[name];
        return (
          <Card key={name}>
            <CardHeader>
              <CardTitle className="capitalize">{name}</CardTitle>
              <CardDescription>
                {c?.latency_ms != null ? `${c.latency_ms} ms` : "—"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-1">
              {c ? (
                <Badge variant={c.status === "ok" ? "success" : "destructive"}>{c.status}</Badge>
              ) : (
                <Badge variant="secondary">unknown</Badge>
              )}
              {c &&
                Object.entries(c.detail).map(([k, v]) => (
                  <p key={k} className="text-muted-foreground text-xs">
                    {k}: <span className="font-mono">{v ?? "not installed"}</span>
                  </p>
                ))}
              {c?.error && <p className="text-destructive text-xs break-all">{c.error}</p>}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
