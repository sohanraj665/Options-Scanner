"use client";

// TradingView Lightweight Charts wrapper for time series (spreads, prices over time).
// Crosshair + value readout come from the library; colours follow the data-viz palette.

import { useEffect, useRef } from "react";
import {
  ColorType,
  createChart,
  LineSeries,
  LineStyle,
  type LineData,
  type UTCTimestamp,
} from "lightweight-charts";

export type TimePoint = { time: UTCTimestamp; value: number };

export function TimeSeriesChart({
  data,
  height = 240,
  color = "#338ced",
  zeroLine = false,
  ariaLabel,
}: {
  data: TimePoint[];
  height?: number;
  color?: string;
  zeroLine?: boolean;
  ariaLabel: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = createChart(ref.current, {
      height,
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#9c9c9c",
        fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
        attributionLogo: false,
      },
      grid: { vertLines: { color: "#303030" }, horzLines: { color: "#303030" } },
      rightPriceScale: { borderColor: "#474747" },
      timeScale: { borderColor: "#474747", timeVisible: true, secondsVisible: false },
    });
    const series = chart.addSeries(LineSeries, { lineWidth: 2, color, priceLineVisible: false });
    series.setData(data as LineData<UTCTimestamp>[]);
    if (zeroLine) {
      series.createPriceLine({ price: 0, color: "#474747", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false });
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [data, height, color, zeroLine]);

  return <div ref={ref} role="img" aria-label={ariaLabel} className="w-full" style={{ height }} />;
}
