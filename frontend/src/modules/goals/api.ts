import { get, request } from "../../lib/http";

export type GoalKind = "milestones" | "number" | "single";
export type GoalStatus = "active" | "done" | "paused" | "dropped";
export type Pace = "done" | "ahead" | "on_track" | "behind" | "late" | "none";

export interface GoalInput {
  title: string;
  area: string;
  why: string | null;
  kind: GoalKind;
  start_value: number | null;
  target_value: number | null;
  unit: string | null;
  target_date: string | null;
  milestones?: string[];
}

export interface Goal extends Omit<GoalInput, "milestones"> {
  id: number;
  current_value: number | null;
  status: GoalStatus;
  done_on: string | null;
  created_on: string;
  demo: boolean;
  milestones: { id: number; title: string; done_on: string | null }[];
  checkpoints: { id: number; day: string; value: number; note: string | null }[];
  share: number;
  expected: number | null;
  pace: Pace;
  days_left: number | null;
}

export const PACE: Record<Pace, { label: string; tone: string }> = {
  done: { label: "Concluída", tone: "green" },
  ahead: { label: "Adiantada", tone: "green" },
  on_track: { label: "No ritmo", tone: "blue" },
  behind: { label: "Atrasada", tone: "amber" },
  late: { label: "Prazo vencido", tone: "red" },
  none: { label: "", tone: "slate" },
};

export const goalsApi = {
  list: () => get<Goal[]>("/api/goals"),
  areas: () => get<string[]>("/api/goals/areas"),
  create: (body: GoalInput) => request<Goal>("POST", "/api/goals", { body }),
  update: (id: number, body: GoalInput) => request<Goal>("PUT", `/api/goals/${id}`, { body }),
  remove: (id: number) => request<void>("DELETE", `/api/goals/${id}`),
  setStatus: (id: number, status: GoalStatus) =>
    request<Goal>("POST", `/api/goals/${id}/status`, { body: { status } }),
  addMilestone: (id: number, title: string) =>
    request<Goal>("POST", `/api/goals/${id}/milestones`, { body: { title } }),
  toggleMilestone: (id: number, milestoneId: number, done: boolean) =>
    request<Goal>("POST", `/api/goals/${id}/milestones/${milestoneId}/done`, { body: { done } }),
  removeMilestone: (id: number, milestoneId: number) =>
    request<Goal>("DELETE", `/api/goals/${id}/milestones/${milestoneId}`),
  recordValue: (id: number, value: number, day?: string) =>
    request<Goal>("POST", `/api/goals/${id}/value`, { body: { value, day } }),
  removeCheckpoint: (id: number, checkpointId: number) =>
    request<Goal>("DELETE", `/api/goals/${id}/checkpoints/${checkpointId}`),
};

/** 72.5 -> "72,5"; integers without decimals. */
export function formatValue(value: number | null, unit?: string | null): string {
  if (value === null) return "—";
  const text = Number.isInteger(value)
    ? value.toLocaleString("pt-BR")
    : value.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
  return unit ? `${text} ${unit}` : text;
}

/** "faltam 12 dias", "vence hoje", "venceu há 3 dias". */
export function daysLeftLabel(days: number | null): string | null {
  if (days === null) return null;
  if (days === 0) return "vence hoje";
  if (days < 0) return `venceu há ${-days} dia${days === -1 ? "" : "s"}`;
  if (days > 60) return `faltam ${Math.round(days / 30)} meses`;
  return `falta${days === 1 ? "" : "m"} ${days} dia${days === 1 ? "" : "s"}`;
}
