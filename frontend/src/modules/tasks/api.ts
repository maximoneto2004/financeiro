import { toISODate } from "../../lib/dates";
import { formatDate } from "../../lib/format";
import { get, request } from "../../lib/http";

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
  /** Route of the page that owns an automatic task (not edited by hand); null on the others. */
  link: string | null;
}

export const tasksApi = {
  list: (status: "open" | "done" | "all" = "open") => get<Task[]>("/api/tasks", { status }),
  create: (body: TaskInput) => request<Task>("POST", "/api/tasks", { body }),
  update: (id: number, body: TaskInput) => request<Task>("PUT", `/api/tasks/${id}`, { body }),
  setDone: (id: number, done: boolean) =>
    request<Task>("POST", `/api/tasks/${id}/done`, { body: { done } }),
  remove: (id: number) => request<void>("DELETE", `/api/tasks/${id}`),
  clearDone: () => request<void>("POST", "/api/tasks/clear-done"),
};

export function dueLabel(task: Task, today = toISODate(new Date())): string | null {
  if (!task.due_date) return null;
  if (task.due_date === today) return "hoje";
  const tomorrow = new Date(`${today}T12:00:00`);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (task.due_date === toISODate(tomorrow)) return "amanhã";
  return formatDate(task.due_date).slice(0, 5);
}
