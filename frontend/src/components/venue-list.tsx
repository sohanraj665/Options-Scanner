"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchVenues, type SourceConfidence, type Venue } from "@/lib/api";

const confidenceVariant: Record<SourceConfidence, "success" | "secondary" | "warning"> = {
  direct: "success",
  high: "secondary",
  medium: "warning",
};

export function VenueList() {
  const [venues, setVenues] = useState<Venue[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchVenues()
      .then(setVenues)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (error) return <p className="text-destructive text-sm">Could not load venues: {error}</p>;
  if (!venues) return <p className="text-muted-foreground text-sm">Loading venues…</p>;

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {venues.map((v) => (
        <Card key={v.code}>
          <CardHeader>
            <CardTitle className="flex items-center justify-between gap-2">
              {v.display_name}
              <Badge variant={confidenceVariant[v.source_confidence]}>
                {v.is_proxy ? `data: ${v.data_source_label}` : "own API"} · {v.source_confidence}
              </Badge>
            </CardTitle>
            <CardDescription>{v.note}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-2">
            <span className="text-muted-foreground text-xs">Options:</span>
            {v.option_underlyings.map((u) => (
              <Badge key={u} variant="outline">
                {u}
              </Badge>
            ))}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
