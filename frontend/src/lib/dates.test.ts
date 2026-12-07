import { describe, expect, it } from "vitest";
import { lastDays, monthRange } from "./dates";

const today = new Date(2026, 11, 7); // 07/12/2026

describe("monthRange", () => {
  it("returns the current month", () => {
    expect(monthRange(0, today)).toEqual({ from: "2026-12-01", to: "2026-12-31" });
  });

  it("crosses the year boundary", () => {
    expect(monthRange(-12, today)).toEqual({ from: "2025-12-01", to: "2025-12-31" });
    expect(monthRange(-10, today)).toEqual({ from: "2026-02-01", to: "2026-02-28" });
  });
});

describe("lastDays", () => {
  it("includes today", () => {
    expect(lastDays(7, today)).toEqual({ from: "2026-12-01", to: "2026-12-07" });
  });
});
