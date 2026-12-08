import { z } from "zod";

/**
 * Public environment, validated once at module load. Anything else (API URL,
 * secrets) stays server-side and is validated in next.config.ts.
 */
const PublicEnv = z.object({
  NEXT_PUBLIC_MOCK: z.enum(["0", "1"]).optional(),
  NEXT_PUBLIC_APP_NAME: z.string().trim().min(1).optional(),
});

const parsed = PublicEnv.safeParse({
  NEXT_PUBLIC_MOCK: process.env.NEXT_PUBLIC_MOCK,
  NEXT_PUBLIC_APP_NAME: process.env.NEXT_PUBLIC_APP_NAME,
});

if (!parsed.success) {
  throw new Error(`Invalid public environment: ${parsed.error.issues.map((i) => i.path.join(".")).join(", ")}`);
}

/** Mock mode is on by default in development; production requires an explicit opt-in. */
export const MOCK_MODE =
  parsed.data.NEXT_PUBLIC_MOCK !== undefined
    ? parsed.data.NEXT_PUBLIC_MOCK === "1"
    : process.env.NODE_ENV === "development";

export const APP_NAME = parsed.data.NEXT_PUBLIC_APP_NAME ?? "PhysioMind";
