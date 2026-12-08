export type Unit = string | null | undefined;

const NO_SPACE_BEFORE = new Set(["%", "°", "‰"]);

export function joinUnit(value: string, unit: Unit): string {
  if (!unit) return value;
  return NO_SPACE_BEFORE.has(unit) ? `${value}${unit}` : `${value} ${unit}`;
}

/** Decimal places the interval half-width supports. Never more than 6. */
export function decimalsFromInterval(low: number, high: number): number {
  const half = Math.abs(high - low) / 2;
  if (!Number.isFinite(half) || half <= 0) return 3;
  // Epsilon absorbs float error so 10.0–10.2 stays 1 decimal, not 2.
  return Math.min(6, Math.max(0, Math.ceil(-Math.log10(half) - 1e-9)));
}

function trimZeros(s: string): string {
  if (!s.includes(".")) return s;
  return s.replace(/0+$/, "").replace(/\.$/, "");
}

export function formatNumber(value: number, decimals?: number): string {
  if (!Number.isFinite(value)) return "Unknown";
  if (decimals !== undefined) return value.toFixed(decimals);
  const abs = Math.abs(value);
  if (abs >= 1000) return Math.round(value).toLocaleString("en-US");
  if (abs >= 10) return trimZeros(value.toFixed(1));
  return trimZeros(value.toPrecision(3));
}

/**
 * The one formatter used by every table, card and report block.
 * Precision follows the interval; no interval means 3 significant digits.
 */
export function formatWithInterval(
  value: number | number[] | null,
  interval: { low: number; high: number } | null,
  unit?: Unit,
): string {
  if (value === null) return "Unknown";
  if (Array.isArray(value)) {
    return `${value.length} values${unit ? ` (${unit})` : ""}`;
  }
  const decimals = interval ? decimalsFromInterval(interval.low, interval.high) : undefined;
  return joinUnit(formatNumber(value, decimals), unit);
}

export function formatInterval(
  interval: { low: number; high: number; level: number } | null,
  unit?: Unit,
): string | null {
  if (!interval) return null;
  const d = decimalsFromInterval(interval.low, interval.high);
  const range = `${interval.low.toFixed(d)}–${interval.high.toFixed(d)}`;
  return joinUnit(range, unit);
}

export function formatPercent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`;
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "Unknown";
  if (seconds < 60) return `${formatNumber(seconds, seconds < 10 ? 1 : 0)} s`;
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds - m * 60);
  return s ? `${m} min ${s} s` : `${m} min`;
}
