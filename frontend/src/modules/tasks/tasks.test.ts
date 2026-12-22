import { describe, expect, it } from "vitest";
import { dueLabel, type Task } from "./api";

const task = (due_date: string | null): Task => ({
  id: 1,
  title: "x",
  notes: null,
  due_date,
  priority: 1,
  done: false,
  done_at: null,
  created_at: "2026-12-01T00:00:00Z",
  overdue: false,
  link: null,
});

describe("dueLabel", () => {
  it("names today, tomorrow and other days", () => {
    expect(dueLabel(task("2026-12-09"), "2026-12-09")).toBe("hoje");
    expect(dueLabel(task("2026-12-10"), "2026-12-09")).toBe("amanhã");
    expect(dueLabel(task("2026-12-20"), "2026-12-09")).toBe("20/12");
    expect(dueLabel(task(null), "2026-12-09")).toBeNull();
  });
});
