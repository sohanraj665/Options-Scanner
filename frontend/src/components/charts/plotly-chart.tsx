"use client";

// Plotly wrapper for analytical plots (IV smiles, term structures).
// Plotly is loaded lazily in the browser to keep it out of the server bundle.
// Pass memoised `data`/`layout`: a new reference re-plots.

import { useEffect, useRef } from "react";
import type { Data, Layout } from "plotly.js-dist-min";

// Chart chrome from the data-viz reference palette (dark steps).
export const CHART = {
  delta: "#338ced", // categorical slot 1
  venue: "#e76624", // categorical slot 2
  ink: "#efefef",
  ink2: "#9c9c9c",
  grid: "#303030",
  axis: "#474747",
  surface: "#151515",
};

const BASE_LAYOUT: Partial<Layout> = {
  autosize: true,
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { family: "system-ui, -apple-system, Segoe UI, sans-serif", size: 11, color: CHART.ink2 },
  margin: { t: 16, r: 16, b: 44, l: 56 },
  hovermode: "x unified",
  hoverlabel: { bgcolor: CHART.surface, bordercolor: CHART.axis, font: { color: CHART.ink } },
  legend: { orientation: "h", x: 0, y: 1.12, font: { color: CHART.ink2 } },
  xaxis: { gridcolor: CHART.grid, linecolor: CHART.axis, zeroline: false, tickfont: { color: CHART.ink2 } },
  yaxis: { gridcolor: CHART.grid, linecolor: CHART.axis, zeroline: false, tickfont: { color: CHART.ink2 } },
};

export function PlotlyChart({
  data,
  layout,
  height = 360,
  ariaLabel,
}: {
  data: Data[];
  layout?: Partial<Layout>;
  height?: number;
  ariaLabel: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let cancelled = false;
    let plotly: typeof import("plotly.js-dist-min") | null = null;
    import("plotly.js-dist-min").then((mod) => {
      if (cancelled) return;
      plotly = mod.default ?? mod;
      plotly.react(
        el,
        data,
        {
          ...BASE_LAYOUT,
          height,
          ...layout,
          xaxis: { ...BASE_LAYOUT.xaxis, ...layout?.xaxis },
          yaxis: { ...BASE_LAYOUT.yaxis, ...layout?.yaxis },
        },
        { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] },
      );
    });
    return () => {
      cancelled = true;
      plotly?.purge(el);
    };
  }, [data, layout, height]);

  return <div ref={ref} role="img" aria-label={ariaLabel} className="w-full" style={{ height }} />;
}
