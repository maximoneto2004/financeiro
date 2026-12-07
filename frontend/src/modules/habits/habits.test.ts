import { describe, expect, it } from "vitest";
import { describeDays } from "./api";

describe("describeDays", () => {
  it("names common schedules", () => {
    expect(describeDays(0b1111111)).toBe("Todo dia");
    expect(describeDays(0b0011111)).toBe("Seg a sex");
    expect(describeDays(0b0000101)).toBe("seg, qua");
  });
});
