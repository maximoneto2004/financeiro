import { toISODate } from "../../lib/dates";
import { formatDate } from "../../lib/format";
import { get, request } from "../../lib/http";

export interface HabitInput {
  name: string;
  icon: string;
  target: number;
  unit: string | null;
  days_mask: number;
  active: boolean;
}

export interface Habit extends HabitInput {
  id: number;
  position: number;
  demo: boolean;
  created_on: string;
  scheduled_today: boolean;
  count_today: number;
  done_today: boolean;
  streak: number;
  best_streak: number;
  rate_30d: number | null;
  /** Last 7 days, oldest first: the count, or -1 when the day is not scheduled. */
  last_days: number[];
}

export interface TaskInput {
  title: string;
  notes: string | null;
  due_date: string | null;
  priority: number;
}

export interface Task extends TaskInput {
  id: number;
  done: boolean;
  done_at: string | null;
  created_at: string;
  overdue: boolean;
}

export const habitsApi = {
  list: (includeInactive = false) =>
    get<Habit[]>("/api/habits/habits", { include_inactive: includeInactive }),
  create: (body: HabitInput) => request<Habit>("POST", "/api/habits/habits", { body }),
  update: (id: number, body: HabitInput) =>
    request<Habit>("PUT", `/api/habits/habits/${id}`, { body }),
  remove: (id: number) => request<void>("DELETE", `/api/habits/habits/${id}`),
  checkin: (id: number, count: number, day?: string) =>
    request<Habit>("PUT", `/api/habits/habits/${id}/checkin`, { body: { count, day } }),
  history: (id: number, days = 91) =>
    get<{ habit_id: number; days: [string, number, boolean][] }>(
      `/api/habits/habits/${id}/history`,
      { days },
    ),
  tasks: (status: "open" | "done" | "all" = "open") => get<Task[]>("/api/habits/tasks", { status }),
  createTask: (body: TaskInput) => request<Task>("POST", "/api/habits/tasks", { body }),
  updateTask: (id: number, body: TaskInput) =>
    request<Task>("PUT", `/api/habits/tasks/${id}`, { body }),
  setDone: (id: number, done: boolean) =>
    request<Task>("POST", `/api/habits/tasks/${id}/done`, { body: { done } }),
  removeTask: (id: number) => request<void>("DELETE", `/api/habits/tasks/${id}`),
  clearDone: () => request<void>("POST", "/api/habits/tasks/clear-done"),
};

export const WEEKDAY_SHORT = ["S", "T", "Q", "Q", "S", "S", "D"]; // Monday first, like the API mask

/** "Todo dia", "Seg a sex" or the list of days. */
export function describeDays(mask: number): string {
  if (mask === 0b1111111) return "Todo dia";
  if (mask === 0b0011111) return "Seg a sex";
  if (mask === 0b1100000) return "Fins de semana";
  const names = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"];
  return names.filter((_, i) => mask & (1 << i)).join(", ");
}

export function dueLabel(task: Task, today = toISODate(new Date())): string | null {
  if (!task.due_date) return null;
  if (task.due_date === today) return "hoje";
  const tomorrow = new Date(`${today}T12:00:00`);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (task.due_date === toISODate(tomorrow)) return "amanhã";
  return formatDate(task.due_date).slice(0, 5);
}
