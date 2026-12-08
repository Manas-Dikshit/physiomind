/** Mock mode is on by default in development; production requires an explicit opt-in. */
export const MOCK_MODE =
  process.env.NEXT_PUBLIC_MOCK !== undefined
    ? process.env.NEXT_PUBLIC_MOCK === "1"
    : process.env.NODE_ENV === "development";

export const APP_NAME = process.env.NEXT_PUBLIC_APP_NAME ?? "PhysioMind";
