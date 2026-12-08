import type { Page } from "@playwright/test";

/** Routes that must render in the mock build, with a landmark that proves data arrived. */
export const ROUTES = [
  { path: "/", landmark: "PhysioMind" },
  { path: "/cardio", landmark: "Upload one recording" },
  { path: "/pulmo", landmark: "Upload one recording" },
  { path: "/neuro", landmark: "Upload one recording" },
  { path: "/methods", landmark: "Validation and limits" },
  { path: "/privacy", landmark: "What is stored" },
  { path: "/about", landmark: "About PhysioMind" },
  { path: "/analysis/an_63025eb3b0b9", landmark: "CardioMind analysis" },
  { path: "/report/an_63025eb3b0b9", landmark: "Report generation is not connected" },
] as const;

export const VALID_ANALYSIS = "an_63025eb3b0b9";

/**
 * Attach console/page error capture. Hydration mismatches are errors even when
 * React only warns, so they fail the same way.
 */
export function captureErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
}

export async function waitForLandmark(page: Page, text: string | RegExp) {
  await page.getByText(text, { exact: false }).first().waitFor({ state: "visible", timeout: 20_000 });
}

export async function setTheme(page: Page, theme: "dark" | "light") {
  await page.addInitScript((value) => {
    window.localStorage.setItem("theme", value);
  }, theme);
}
