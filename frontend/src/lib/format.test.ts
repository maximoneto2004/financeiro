import { describe, expect, it } from "vitest";
import { formatBRL, formatDate, formatMonth, formatShortMonth, percentChange } from "./format";

const normalize = (s: string) => s.replace(/\s/g, " ");

describe("formatBRL", () => {
  it("formats cents as reais", () => {
    expect(normalize(formatBRL(123456))).toBe("R$ 1.234,56");
    expect(normalize(formatBRL(5))).toBe("R$ 0,05");
  });

  it("keeps the sign of outflows", () => {
    expect(normalize(formatBRL(-9990))).toBe("-R$ 99,90");
  });
});

describe("formatDate", () => {
  it("converts ISO dates to dd/mm/aaaa", () => {
    expect(formatDate("2026-12-07")).toBe("07/12/2026");
    expect(formatDate("2026-01-31T23:59:59-03:00")).toBe("31/01/2026");
  });

  it("returns unknown input unchanged", () => {
    expect(formatDate("ontem")).toBe("ontem");
  });
});

describe("formatMonth", () => {
  it("names the month in pt-BR", () => {
    expect(formatMonth("2026-03")).toBe("março de 2026");
  });
});

describe("percentChange", () => {
  it("rounds and handles a zero base", () => {
    expect(percentChange(110, 100)).toBe(10);
    expect(percentChange(50, 0)).toBeNull();
  });
});

describe("formatShortMonth", () => {
  it("abbreviates", () => {
    expect(formatShortMonth("2026-12")).toBe("dez/26");
  });
});
