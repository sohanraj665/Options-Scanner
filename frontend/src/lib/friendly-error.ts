// Turn raw backend / network errors into a sentence a user can act on.
// The raw text is kept for a "technical details" disclosure.

export type FriendlyError = { title: string; hint: string; raw: string };

const RULES: { test: RegExp; title: string; hint: string }[] = [
  {
    test: /upgrade_required/i,
    title: "Part of a paid plan",
    hint: "This feature needs the Pro or Elite plan. See Plans & pricing in the menu.",
  },
  {
    test: /log in to use this|HTTP 401/i,
    title: "Please log in",
    hint: "This needs an account. Log in or create a free one.",
  },
  {
    test: /backend server not connected/i,
    title: "Live data is not connected yet",
    hint: "This website is deployed, but its data server is not linked yet. The site owner needs to set BACKEND_ORIGIN on Netlify.",
  },
  {
    test: /too many requests/i,
    title: "You're going a bit fast",
    hint: "Too many requests from your connection in a short time. Wait a few seconds; the page retries on its own.",
  },
  {
    test: /failed to fetch|networkerror|load failed|ECONNREFUSED/i,
    title: "Can't reach the backend",
    hint: "The data server is not responding. If you run it locally, check `docker compose ps` — the page retries automatically.",
  },
  {
    test: /ingestion is disabled|HTTP 503/i,
    title: "Live data is switched off",
    hint: "The backend is running without market-data ingestion. Start it with INGESTION_ENABLED=true.",
  },
  {
    test: /retCode=10006|too many visits|rate limit|HTTP 429/i,
    title: "An exchange is rate-limiting us",
    hint: "The exchange asked us to slow down for a moment. Prices may be a few seconds older than usual; it recovers on its own.",
  },
  {
    test: /not in the latest scan|not found in the latest scan|pair not found/i,
    title: "This opportunity just disappeared",
    hint: "Prices moved and it is no longer in the latest scan. Pick another row.",
  },
  {
    test: /stale/i,
    title: "Prices are a little old",
    hint: "A quote is older than 60 seconds. Wait for the next scan (a few seconds).",
  },
  {
    test: /timeout|timed out/i,
    title: "An exchange answered too slowly",
    hint: "The request timed out. It will be retried on the next scan.",
  },
];

export function friendlyError(raw: string): FriendlyError {
  for (const r of RULES) {
    if (r.test.test(raw)) return { title: r.title, hint: r.hint, raw };
  }
  return { title: "Something went wrong", hint: "The page keeps retrying in the background.", raw };
}

/** Short user-facing reason for a data-source error string (feed status chips). */
export function feedErrorLabel(raw: string | null): string | null {
  if (!raw) return null;
  return friendlyError(raw).title;
}
