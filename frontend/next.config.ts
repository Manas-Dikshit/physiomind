import type { NextConfig } from "next";

/**
 * The browser only ever talks to this origin. /api/v1 is proxied to the
 * analysis service when API_INTERNAL_URL is set (see .env.example).
 */
const API_INTERNAL_URL = process.env.API_INTERNAL_URL;

const nextConfig: NextConfig = {
  reactCompiler: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    if (!API_INTERNAL_URL) return [];
    return [
      {
        source: "/api/v1/:path*",
        destination: `${API_INTERNAL_URL.replace(/\/$/, "")}/:path*`,
      },
    ];
  },
};

export default nextConfig;
