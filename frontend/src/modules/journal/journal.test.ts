import { describe, expect, it } from "vitest";
import { parseTags } from "./api";

describe("parseTags", () => {
  it("splits, cleans and dedupes", () => {
    expect(parseTags("Trabalho, #foco  treino foco")).toEqual(["trabalho", "foco", "treino"]);
    expect(parseTags("  ")).toEqual([]);
  });
});
