// Writes out/_redirects for the Netlify static export: proxy the API to the backend
// server (status 200 = proxy, not a browser redirect). BACKEND_ORIGIN comes from Netlify's
// environment variables, e.g. http://203.0.113.7:8000
import { writeFileSync } from "node:fs";

const origin = (process.env.BACKEND_ORIGIN ?? "").trim().replace(/\/+$/, "");
if (!/^https?:\/\/[^\s/]+$/.test(origin)) {
  console.error(
    `BACKEND_ORIGIN must look like http://<server-ip>:8000 (got "${origin}"). ` +
      "Set it in Netlify: Site configuration > Environment variables, then redeploy.",
  );
  process.exit(1);
}
const rules = [
  `/api/*     ${origin}/api/:splat     200`,
  `/health/*  ${origin}/health/:splat  200`,
];
writeFileSync("out/_redirects", rules.join("\n") + "\n");
console.log(`_redirects: /api and /health -> ${origin}`);
