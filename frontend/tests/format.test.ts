import { describe, expect, it } from "vitest";

import {
  decimalsFromInterval,
  formatDuration,
  formatInterval,
  formatWithInterval,
  joinUnit,
} from "@/lib/format/number";

describe("precision follows the interval", () => {
  it("derives decimals from the half-width", () => {
    expect(decimalsFromInterval(10, 12)).toBe(0);
    expect(decimalsFromInterval(10, 10.2)).toBe(1);
    expect(decimalsFromInterval(10, 10.02)).toBe(2);
    expect(decimalsFromInterval(10, 10)).toBe(3);
  });

  it("never shows more precision than the interval supports", () => {
    expect(formatWithInterval(61.37, { low: 58, high: 64 }, "bpm")).toBe("61 bpm");
    expect(formatWithInterval(1.23456, { low: 1.2, high: 1.3 }, "mV")).toBe("1.23 mV");
  });

  it("prints a range with the unit once", () => {
    expect(formatInterval({ low: 58, high: 64, level: 0.95 }, "bpm")).toBe("58–64 bpm");
    expect(formatInterval(null, "bpm")).toBeNull();
  });

  it("handles arrays without inventing a value", () => {
    expect(formatWithInterval([1, 2, 3], null, "Hz")).toBe("3 values (Hz)");
    expect(formatWithInterval(null, null, "ms")).toBe("Unknown");
  });

  it("joins units without a space only for symbols", () => {
    expect(joinUnit("42", "%")).toBe("42%");
    expect(joinUnit("42", "ms")).toBe("42 ms");
    expect(joinUnit("42", null)).toBe("42");
  });

  it("formats durations from the reported seconds", () => {
    expect(formatDuration(null)).toBe("Unknown");
    expect(formatDuration(40)).toBe("40 s");
    expect(formatDuration(95)).toBe("1 min 35 s");
    expect(formatDuration(120)).toBe("2 min");
  });
});
