// Shared chart tokens. Categorical order is the validated reference palette (dataviz skill):
// fixed order, never cycled; past the last slot, fold into "Outras".
export const PALETTE = [
  "#257de0", // blue
  "#f47230", // orange
  "#00b894", // aqua
  "#f2a600", // yellow
  "#ee7fac", // magenta
  "#008a17", // green
  "#6a4ce2", // violet
  "#ec4647", // red
];
export const OTHERS = "#cbd5e1";
export const GRID = "#e2e8f0";
export const AXIS = "#64748b";
export const SURFACE = "#ffffff";

// Sequential blue ramp (light -> dark) for magnitude, e.g. the spending calendar.
export const BLUE_RAMP = [
  "#f1f5f9",
  "#cce3fd",
  "#9dc8f7",
  "#6aabf1",
  "#338ced",
  "#2370cd",
  "#0f4a96",
];

export function rampColor(value: number, max: number): string {
  if (value <= 0 || max <= 0) return BLUE_RAMP[0];
  const steps = BLUE_RAMP.length - 1;
  return BLUE_RAMP[Math.min(steps, 1 + Math.floor((value / max) * (steps - 0.001)))];
}

/** Text color that stays readable on a ramp step. */
export function inkOn(color: string): string {
  return BLUE_RAMP.indexOf(color) >= 4 ? "#ffffff" : "#334155";
}

export interface DonutSlice {
  key: string;
  label: string;
  color: string;
  cents: number;
}

/** Keep the biggest slices and fold the rest into "Outras". */
export function foldSlices(slices: DonutSlice[], max = 7): DonutSlice[] {
  const sorted = [...slices].filter((s) => s.cents > 0).sort((a, b) => b.cents - a.cents);
  if (sorted.length <= max) return sorted;
  const kept = sorted.slice(0, max - 1);
  const rest = sorted.slice(max - 1).reduce((sum, s) => sum + s.cents, 0);
  return [...kept, { key: "__others", label: "Outras", color: OTHERS, cents: rest }];
}

export function share(part: number, total: number): string {
  if (!total) return "0%";
  const pct = (part / total) * 100;
  return `${pct < 10 ? pct.toFixed(1).replace(".", ",") : Math.round(pct)}%`;
}

/**
 * Y domain with breathing room, so a flat or nearly flat series does not get repeated
 * tick labels (e.g. "-2,7 mil" four times). Values in cents.
 */
export function paddedDomain(values: number[], includeZero = false): [number, number] {
  if (!values.length) return [0, 1];
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (includeZero) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  const pad = Math.max((max - min) * 0.15, Math.max(Math.abs(min), Math.abs(max)) * 0.2, 10_000);
  const step = 10 ** Math.max(2, Math.floor(Math.log10(pad)));
  return [Math.floor((min - pad) / step) * step, Math.ceil((max + pad) / step) * step];
}
