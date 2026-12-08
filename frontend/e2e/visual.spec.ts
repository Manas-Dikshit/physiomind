import { expect, test } from "@playwright/test";

import { setTheme, VALID_ANALYSIS, waitForLandmark } from "./helpers";

/**
 * Visual baselines. Chromium only: engines rasterise fonts differently, so a
 * cross-browser pixel baseline is noise, not a signal.
 */
test.skip(({ browserName }) => browserName !== "chromium", "visual baselines are Chromium-only");

const WIDTHS = [375, 768, 1280, 1920] as const;
const THEMES = ["dark", "light"] as const;
const PAGES = [
  { name: "home", path: "/", landmark: "PhysioMind" },
  { name: "analysis", path: `/analysis/${VALID_ANALYSIS}`, landmark: "CardioMind analysis" },
] as const;

for (const item of PAGES) {
  for (const theme of THEMES) {
    for (const width of WIDTHS) {
      test(`${item.name} ${theme} ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 });
        await setTheme(page, theme);
        await page.goto(item.path);
        await waitForLandmark(page, item.landmark);
        await page.evaluate(() => document.fonts.ready);
        await page.waitForTimeout(900);

        await expect(page).toHaveScreenshot(`${item.name}-${theme}-${width}.png`, {
          animations: "disabled",
          maxDiffPixelRatio: 0.02,
        });
      });
    }
  }
}
