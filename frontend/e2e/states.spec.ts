import { expect, test } from "@playwright/test";

import { captureErrors, waitForLandmark } from "./helpers";

const CASES = [
  { domain: "cardio", file: "too-short-ecg.edf", title: "Too little signal" },
  { domain: "cardio", file: "corrupted.edf", title: "File could not be read" },
  { domain: "cardio", file: "resting-eeg.edf", title: "Not analysable here" },
  { domain: "cardio", file: "100.hea", title: "Recording is incomplete" },
  { domain: "cardio", file: "resting-ecg.csv", title: "Ready to analyse" },
  { domain: "pulmo", file: "noise-flow.csv", title: "Ready to analyse" },
  { domain: "neuro", file: "truncated-eeg.edf", title: "Recording is incomplete" },
] as const;

for (const item of CASES) {
  test(`${item.domain}: ${item.file} resolves to "${item.title}"`, async ({ page }) => {
    const errors = captureErrors(page);
    await page.goto(`/${item.domain}`);
    await waitForLandmark(page, "Upload one recording");
    await page.getByText("Development fixtures for this domain").click();
    await page.locator(`button[title="${item.file}"]`).click();
    await expect(page.getByRole("heading", { name: item.title })).toBeVisible({ timeout: 20_000 });

    const start = page.getByRole("button", { name: "Start analysis" });
    if (item.title === "Ready to analyse" || item.title === "Recording is incomplete") {
      await expect(start).toBeEnabled();
    } else {
      await expect(start).toBeDisabled();
    }
    await page.waitForTimeout(400);
    expect(errors).toEqual([]);
  });
}

const RESULTS = [
  { id: "an_14138897b799", heading: "CardioMind analysis", noise: null },
  { id: "an_415bcc08acfa", heading: "CardioMind analysis", noise: "No repeatable cardiac waveform found" },
  { id: "an_3782a0184c20", heading: "PulmoMind analysis", noise: null },
  { id: "an_57b2132e725a", heading: "PulmoMind analysis", noise: "No recognisable respiratory pattern" },
  { id: "an_55ed5e10080f", heading: "NeuroMind analysis", noise: null },
  { id: "an_36afcceaab4b", heading: "NeuroMind analysis", noise: "No recognisable neural signal pattern" },
  { id: "an_a186db7a34ee", heading: "NeuroMind analysis", noise: null },
] as const;

for (const result of RESULTS) {
  test(`${result.id} opens with its unknown and finding sections`, async ({ page }) => {
    const errors = captureErrors(page);
    await page.goto(`/analysis/${result.id}`);
    await expect(page.getByRole("heading", { name: result.heading })).toBeVisible({ timeout: 20_000 });

    await page.getByRole("tab", { name: /Parameters/ }).click();
    await expect(page.getByRole("heading", { name: "Unknown, with reasons" })).toBeVisible();

    if (result.noise) {
      await page.getByRole("tab", { name: /Findings/ }).click();
      await expect(page.getByText(result.noise)).toBeVisible();
    }
    await page.waitForTimeout(400);
    expect(errors).toEqual([]);
  });
}
