import path from "node:path";
import type { NextConfig } from "next";

// Pin the project root: a stray lockfile in a parent directory (e.g. the user's home
// folder) must not be mistaken for the workspace root.
const projectRoot = path.resolve(__dirname);

// STATIC_EXPORT=1 (Netlify): plain HTML/JS in out/, no Node server. Every page is static
// and fetches data in the browser. The browser calls /api/* and /health/* on the site
// itself and Netlify's _redirects proxy them to the backend (scripts/write-redirects.mjs),
// so the site stays HTTPS even though the backend has no domain or certificate.
const staticExport = process.env.STATIC_EXPORT === "1";
// Local `next start` alternative: the same proxy done by Next.js.
const backendOrigin = process.env.BACKEND_ORIGIN?.replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // Docker image: self-contained server bundle. Netlify: static export.
  output: staticExport ? "export" : "standalone",
  // Export /scanner as scanner/index.html so any static file server (Netlify, or the
  // backend's StaticFiles on Render) serves it without extra rules.
  trailingSlash: staticExport,
  outputFileTracingRoot: projectRoot,
  // Not supported with a static export; nothing here uses "use cache", so the export
  // only loses build-time strictness, not behaviour.
  cacheComponents: !staticExport,
  partialPrefetching: !staticExport,
  turbopack: {
    root: projectRoot,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(!staticExport && backendOrigin
    ? {
        async rewrites() {
          return [
            { source: "/api/:path*", destination: `${backendOrigin}/api/:path*` },
            { source: "/health/:path*", destination: `${backendOrigin}/health/:path*` },
          ];
        },
      }
    : {}),
};

export default nextConfig;
