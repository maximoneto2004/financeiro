import { describe, expect, it } from "vitest";
import { addMonths, expiryLabel } from "./api";

describe("documents helpers", () => {
  it("adds months keeping the day when possible", () => {
    expect(addMonths("2026-01-31", 1)).toBe("2026-02-28");
    expect(addMonths("2026-12-07", 12)).toBe("2027-12-07");
  });
  it("describes expiry", () => {
    expect(expiryLabel(-1)).toBe("venceu há 1 dia");
    expect(expiryLabel(0)).toBe("vence hoje");
    expect(expiryLabel(20)).toBe("vence em 20 dias");
    expect(expiryLabel(90)).toBe("vence em 3 meses");
    expect(expiryLabel(800)).toBe("vence em 2 anos");
    expect(expiryLabel(null)).toBe("sem data de validade");
  });
});
