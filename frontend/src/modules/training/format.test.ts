import { describe, expect, it } from "vitest";
import { formatKg, formatTonnes, parseKg } from "./api";

describe("training formats", () => {
  it("formats kilos and tonnes", () => {
    expect(formatKg(62500)).toBe("62,5 kg");
    expect(formatKg(60000)).toBe("60 kg");
    expect(formatTonnes(1_250_000)).toBe("1,3 t");
    expect(formatTonnes(800_000)).toBe("800 kg");
  });
  it("parses typed weights", () => {
    expect(parseKg("62,5")).toBe(62500);
    expect(parseKg("")).toBe(0);
    expect(parseKg("abc")).toBe(0);
  });
});
