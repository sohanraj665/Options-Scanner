// Writes out/_redirects for the Netlify static export.
// With BACKEND_ORIGIN (e.g. http://203.0.113.7:8000, from Netlify's environment variables):
// proxy /api and /health to the backend (status 200 = proxy, not a browser redirect).
// Without it: the site still deploys, and every API call gets a JSON 404 saying the
// backend is not connected yet, which the pages show as a friendly message.
import { writeFileSync } from "node:fs";

const origin = (process.env.BACKEND_ORIGIN ?? "").trim().replace(/\/+$/, "");
let rules;
if (origin === "") {
  console.warn(
    "WARNING: BACKEND_ORIGIN is not set, so the site deploys without live data. Set it in " +
      "Netlify (Site configuration > Environment variables) to http://<server-ip>:8000 and redeploy.",
  );
  writeFileSync(
    "out/backend-offline.json",
    JSON.stringify({
      detail: "Backend server not connected yet: set BACKEND_ORIGIN in Netlify and redeploy.",
    }) + "\n",
  );
  rules = ["/api/*     /backend-offline.json  404", "/health/*  /backend-offline.json  404"];
} else if (/^https?:\/\/[^\s/]+$/.test(origin)) {
  rules = [`/api/*     ${origin}/api/:splat     200`, `/health/*  ${origin}/health/:splat  200`];
} else {
  console.error(`BACKEND_ORIGIN must look like http://<server-ip>:8000 with no path (got "${origin}").`);
  process.exit(1);
}
writeFileSync("out/_redirects", rules.join("\n") + "\n");
console.log(`_redirects:\n${rules.join("\n")}`);
