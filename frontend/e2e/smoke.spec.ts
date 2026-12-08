import { expect, test } from "@playwright/test";

import { captureErrors, ROUTES, VALID_ANALYSIS, waitForLandmark } from "./helpers";

for (const route of ROUTES) {
  test(`${route.path} renders without console errors`, async ({ page }) => {
    const errors = captureErrors(page);
    await page.goto(route.path);
    await waitForLandmark(page, route.landmark);
    await expect(page.locator("main")).toBeVisible();
    // Give late hydration warnings a chance to surface.
    await page.waitForTimeout(600);
    expect(errors).toEqual([]);
  });
}

test("the mock service worker registers before any data request", async ({ page }) => {
  await page.goto("/cardio");
  await waitForLandmark(page, "Upload one recording");
  const registration = await page.evaluate(async () => {
    const ready = await navigator.serviceWorker.ready;
    return { active: ready.active?.scriptURL ?? null, controller: !!navigator.serviceWorker.controller };
  });
  expect(registration.active).toContain("/mockServiceWorker.js");
  expect(registration.controller).toBe(true);
});

test("upload, probe and analysis complete end to end", async ({ page }) => {
  const errors = captureErrors(page);
  await page.goto("/cardio");
  await waitForLandmark(page, "Upload one recording");

  await page.getByText("Development fixtures for this domain").click();
  await page.locator('button[title="resting-ecg.edf"]').click();

  await expect(page.getByRole("heading", { name: "Ready to analyse" })).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Start analysis" }).click();

  await expect(page).toHaveURL(new RegExp(`/analysis/${VALID_ANALYSIS}`), { timeout: 20_000 });
  await expect(page.getByRole("heading", { name: "CardioMind analysis" })).toBeVisible({ timeout: 20_000 });
  await page.getByRole("tab", { name: "Parameters" }).click();
  await expect(page.getByRole("table")).toBeVisible();
  await page.waitForTimeout(600);
  expect(errors).toEqual([]);
});
