import { describe, expect, it } from "vitest";
import { centsToInput, parseMoney } from "./money";

describe("parseMoney", () => {
  it.each([
    ["1.234,56", 123456],
    ["1234.5", 123450],
    ["R$ 300", 30000],
    ["20 mil", 2000000],
    ["20.000", 2000000],
    ["-50,00", -5000],
  ])("%s -> %d", (input, cents) => {
    expect(parseMoney(input)).toBe(cents);
  });

  it("rejects garbage", () => {
    expect(parseMoney("abc")).toBeNull();
    expect(parseMoney("")).toBeNull();
  });
});

describe("centsToInput", () => {
  it("formats with a comma", () => {
    expect(centsToInput(123456)).toBe("1234,56");
  });
});
