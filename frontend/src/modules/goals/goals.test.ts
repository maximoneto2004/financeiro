import { describe, expect, it } from "vitest";
import { daysLeftLabel, formatValue } from "./api";

describe("goal labels", () => {
  it("formats values in pt-BR", () => {
    expect(formatValue(72.5, "kg")).toBe("72,5 kg");
    expect(formatValue(10)).toBe("10");
    expect(formatValue(null)).toBe("—");
  });
  it("describes the time left", () => {
    expect(daysLeftLabel(1)).toBe("falta 1 dia");
    expect(daysLeftLabel(12)).toBe("faltam 12 dias");
    expect(daysLeftLabel(0)).toBe("vence hoje");
    expect(daysLeftLabel(-3)).toBe("venceu há 3 dias");
    expect(daysLeftLabel(150)).toBe("faltam 5 meses");
  });
});
