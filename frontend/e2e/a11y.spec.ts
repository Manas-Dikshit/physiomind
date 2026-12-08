import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { ROUTES, waitForLandmark } from "./helpers";

// One browser is enough for a deterministic WCAG scan; layout bugs are caught
// by the visual baselines and the mobile test.
test.skip(({ browserName }) => browserName !== "chromium", "axe runs in Chromium only");

for (const route of ROUTES) {
  test(`${route.path} has no serious or critical accessibility violations`, async ({ page }) => {
    await page.goto(route.path);
    await waitForLandmark(page, route.landmark);
    await page.waitForTimeout(300);

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();

    const blocking = results.violations.filter(
      (violation) => violation.impact === "serious" || violation.impact === "critical",
    );
    expect(
      blocking.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.map((n) => n.target) })),
    ).toEqual([]);
  });
}
