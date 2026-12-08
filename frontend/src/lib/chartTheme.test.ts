import { describe, expect, it } from "vitest";
import { BLUE_RAMP, OTHERS, foldSlices, paddedDomain, rampColor, share } from "./chartTheme";

describe("foldSlices", () => {
  it("keeps the biggest slices and folds the rest into Outras", () => {
    const slices = Array.from({ length: 9 }, (_, i) => ({
      key: String(i),
      label: `c${i}`,
      color: "#000",
      cents: (i + 1) * 100,
    }));
    const folded = foldSlices(slices, 4);
    expect(folded.map((s) => s.label)).toEqual(["c8", "c7", "c6", "Outras"]);
    expect(folded[3].cents).toBe(100 + 200 + 300 + 400 + 500 + 600);
    expect(folded[3].color).toBe(OTHERS);
  });

  it("drops empty slices", () => {
    expect(foldSlices([{ key: "a", label: "a", color: "#000", cents: 0 }])).toEqual([]);
  });
});

describe("ramp and share", () => {
  it("maps zero to the lightest step and the max to the darkest", () => {
    expect(rampColor(0, 100)).toBe(BLUE_RAMP[0]);
    expect(rampColor(100, 100)).toBe(BLUE_RAMP[BLUE_RAMP.length - 1]);
    expect(rampColor(1, 100)).toBe(BLUE_RAMP[1]);
  });

  it("formats shares in pt-BR", () => {
    expect(share(25, 1000)).toBe("2,5%");
    expect(share(500, 1000)).toBe("50%");
    expect(share(1, 0)).toBe("0%");
  });
});

describe("paddedDomain", () => {
  it("opens up a flat series", () => {
    const [lo, hi] = paddedDomain([-270_000, -270_000]);
    expect(lo).toBeLessThan(-270_000);
    expect(hi).toBeGreaterThan(-270_000);
    expect(hi - lo).toBeGreaterThanOrEqual(100_000);
  });
});
