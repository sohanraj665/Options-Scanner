import path from "node:path";
import type { NextConfig } from "next";

// Pin the project root: a stray lockfile in a parent directory (e.g. the user's home
// folder) must not be mistaken for the workspace root.
const projectRoot = path.resolve(__dirname);

// Netlify deployment: the browser calls /api/* and /health/* on the site itself and
// Next.js proxies them to the backend server, so the site stays HTTPS even though the
// backend has no domain or certificate. Set BACKEND_ORIGIN (e.g. http://203.0.113.7:8000)
// in Netlify's environment variables and NEXT_PUBLIC_API_BASE_URL to an empty string.
const backendOrigin = process.env.BACKEND_ORIGIN?.replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // Self-contained server bundle for the Docker image (Netlify uses its own adapter).
  output: process.env.NETLIFY ? undefined : "standalone",
  outputFileTracingRoot: projectRoot,
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: projectRoot,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    if (!backendOrigin) return [];
    return [
      { source: "/api/:path*", destination: `${backendOrigin}/api/:path*` },
      { source: "/health/:path*", destination: `${backendOrigin}/health/:path*` },
    ];
  },
};

export default nextConfig;
