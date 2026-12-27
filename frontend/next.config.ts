import path from "node:path";
import type { NextConfig } from "next";

// Pin the project root: a stray lockfile in a parent directory (e.g. the user's home
// folder) must not be mistaken for the workspace root.
const projectRoot = path.resolve(__dirname);

const nextConfig: NextConfig = {
  // Self-contained server bundle for the Docker image.
  output: "standalone",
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
};

export default nextConfig;
