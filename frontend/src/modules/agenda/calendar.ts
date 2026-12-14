import { toISODate } from "../../lib/dates";
import type { Task } from "../tasks/api";

/** The days shown for a month: whole weeks, Monday first, as "YYYY-MM-DD". */
export function monthGrid(month: string): string[] {
  const [y, m] = month.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const start = new Date(y, m - 1, 1 - ((first.getDay() + 6) % 7));
  const last = new Date(y, m, 0);
  const end = new Date(y, m, 0 + ((7 - last.getDay()) % 7));
  const days: string[] = [];
  for (const d = start; d <= end; d.setDate(d.getDate() + 1)) days.push(toISODate(d));
  return days;
}

/** Days between two "YYYY-MM-DD" dates, inclusive of the first. */
export function daysBetween(from: string, to: string): number {
  const a = new Date(`${from}T12:00:00`).getTime();
  const b = new Date(`${to}T12:00:00`).getTime();
  return Math.round((b - a) / 86_400_000);
}

/** Tasks due on a day; on today also the open overdue ones. */
export function tasksForDay(tasks: Task[], day: string, today = toISODate(new Date())): Task[] {
  return tasks.filter(
    (t) => t.due_date === day || (day === today && !t.done && !!t.due_date && t.due_date < day),
  );
}
