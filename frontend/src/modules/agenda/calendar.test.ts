import { describe, expect, it } from "vitest";
import type { Task } from "../tasks/api";
import { daysBetween, monthGrid, tasksForDay } from "./calendar";

describe("monthGrid", () => {
  it("covers whole weeks from Monday to Sunday", () => {
    const days = monthGrid("2026-12"); // 1 Dec 2026 is a Tuesday, 31 Dec a Thursday
    expect(days[0]).toBe("2026-11-30");
    expect(days.at(-1)).toBe("2027-01-03");
    expect(days.length % 7).toBe(0);
  });
  it("handles a month that starts on Monday", () => {
    expect(monthGrid("2026-06")[0]).toBe("2026-06-01");
  });
});

describe("daysBetween", () => {
  it("counts calendar days", () => {
    expect(daysBetween("2026-12-30", "2027-01-02")).toBe(3);
  });
});

describe("tasksForDay", () => {
  const t = (id: number, due_date: string | null, done = false) =>
    ({ id, title: String(id), notes: null, due_date, priority: 1, done }) as Task;
  const tasks = [t(1, "2026-12-14"), t(2, "2026-12-10"), t(3, "2026-12-10", true), t(4, null)];
  it("adds open overdue tasks only on today", () => {
    expect(tasksForDay(tasks, "2026-12-14", "2026-12-14").map((x) => x.id)).toEqual([1, 2]);
    expect(tasksForDay(tasks, "2026-12-10", "2026-12-14").map((x) => x.id)).toEqual([2, 3]);
  });
});
