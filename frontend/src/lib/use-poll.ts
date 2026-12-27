"use client";

import { useEffect, useState } from "react";

import { getJson } from "@/lib/api";

type PollState<T> = { path: string | null; data: T | null; error: string | null; at: number | null };

/**
 * Poll a backend GET path. A new `path` (e.g. changed filters) refetches immediately;
 * `paused` stops the timer but keeps the last data on screen. Pass `null` to skip.
 */
export function usePoll<T>(path: string | null, intervalMs: number, paused = false) {
  const [state, setState] = useState<PollState<T>>({ path: null, data: null, error: null, at: null });

  useEffect(() => {
    if (path === null) return;
    let alive = true;
    const load = () =>
      getJson<T>(path)
        .then((data) => {
          if (alive) setState({ path, data, error: null, at: Date.now() });
        })
        .catch((e: unknown) => {
          if (alive) setState((s) => ({ ...s, path, error: e instanceof Error ? e.message : String(e) }));
        });
    load();
    if (paused || intervalMs <= 0) {
      return () => {
        alive = false;
      };
    }
    const id = setInterval(load, intervalMs);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [path, intervalMs, paused]);

  return {
    data: state.data,
    error: state.error,
    updatedAt: state.at,
    /** true while the shown data belongs to an older path (filters just changed) */
    stale: state.path !== path,
    loading: state.data === null && state.error === null,
  };
}

/**
 * Re-render every `ms` and return the current time (for countdowns and "x s ago").
 * Returns 0 during prerender / first paint: the clock is only read in the browser.
 */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(0);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, ms);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [ms]);
  return now;
}
