import { describe, expect, it } from "vitest";
import { greeting, longDate } from "./today";

describe("today header", () => {
  it("greets by the hour", () => {
    expect(greeting(new Date(2026, 11, 7, 8))).toBe("Bom dia");
    expect(greeting(new Date(2026, 11, 7, 14))).toBe("Boa tarde");
    expect(greeting(new Date(2026, 11, 7, 21))).toBe("Boa noite");
  });
  it("writes the date in Portuguese", () => {
    expect(longDate(new Date(2026, 11, 7, 12))).toBe("segunda, 7 de dezembro");
  });
});
