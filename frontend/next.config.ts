import { PHASE_PRODUCTION_BUILD } from "next/constants";
import type { NextConfig } from "next";
import { z } from "zod";

/**
 * The browser only ever talks to this origin. /api/v1 is proxied to the
 * analysis service when API_INTERNAL_URL is set (see .env.example).
 */
const ServerEnv = z.object({
  API_INTERNAL_URL: z.string().url().optional().or(z.literal("")),
  NEXT_PUBLIC_MOCK: z.enum(["0", "1"]).optional(),
});

const parsedEnv = ServerEnv.safeParse({
  API_INTERNAL_URL: process.env.API_INTERNAL_URL,
  NEXT_PUBLIC_MOCK: process.env.NEXT_PUBLIC_MOCK,
});

if (!parsedEnv.success) {
  throw new Error(
    `Invalid server environment: ${parsedEnv.error.issues.map((i) => `${i.path.join(".")} ${i.message}`).join("; ")}`,
  );
}

const API_INTERNAL_URL = parsedEnv.data.API_INTERNAL_URL;

const SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "X-DNS-Prefetch-Control", value: "off" },
];

export default function config(phase: string): NextConfig {
  if (phase === PHASE_PRODUCTION_BUILD && parsedEnv.data.NEXT_PUBLIC_MOCK === "1") {
    throw new Error("NEXT_PUBLIC_MOCK=1 is not allowed in a production build.");
  }

  return {
    reactCompiler: true,
    turbopack: {
      rules: {
        "*.css": {
          loaders: ["@tailwindcss/turbopack"],
          as: "*.css",
        },
      },
    },
    async headers() {
      return [{ source: "/:path*", headers: SECURITY_HEADERS }];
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
}
