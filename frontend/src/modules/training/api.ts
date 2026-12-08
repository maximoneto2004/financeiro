import { get, request } from "../../lib/http";

export interface Exercise {
  id: number;
  name: string;
  muscle_group: string;
  bodyweight: boolean;
  notes: string | null;
  active: boolean;
  workouts: number;
  last_date: string | null;
}

export interface SetData {
  exercise_id: number;
  reps: number;
  weight_g: number;
  rpe_x10: number | null;
  warmup: boolean;
}

export interface WorkoutSet extends SetData {
  id: number;
  position: number;
  exercise: string;
}

export interface Workout {
  id: number;
  date: string;
  title: string;
  notes: string | null;
  duration_min: number | null;
  demo: boolean;
  sets: WorkoutSet[];
  volume_g: number;
  exercises: number;
}

export interface WorkoutInput {
  date: string;
  title: string;
  notes: string | null;
  duration_min: number | null;
  sets: SetData[];
}

export interface PersonalRecord {
  kind: "weight" | "e1rm" | "volume" | "reps";
  label: string;
  exercise_id: number;
  exercise: string;
  date: string;
  workout_id: number;
  value: number;
  detail: string;
}

export interface Medal {
  key: string;
  name: string;
  description: string;
  earned: boolean;
  progress: number;
}

export interface LoadGoal {
  id: number;
  exercise_id: number;
  exercise: string;
  target_weight_g: number;
  target_reps: number;
  best_g: number;
  share: number;
  achieved_at: string | null;
}

export interface Overview {
  streak: { current_weeks: number; best_weeks: number; this_week: number; target: number };
  total_workouts: number;
  total_volume_g: number;
  month_workouts: number;
  recent: Workout[];
  records: PersonalRecord[];
  medals: Medal[];
  goals: LoadGoal[];
  weeks: { week: string; workouts: number; volume_g: number }[];
  muscle_split: { muscle_group: string; sets: number; volume_g: number }[];
  titles: string[];
  demo: boolean;
}

export interface ExerciseProgress {
  exercise: Exercise;
  points: {
    date: string;
    workout_id: number;
    top_weight_g: number;
    top_reps: number;
    best_e1rm_g: number;
    volume_g: number;
    sets: number;
  }[];
  records: PersonalRecord[];
  best_weight_g: number;
  best_e1rm_g: number;
}

export interface Saved {
  workout: Workout;
  new_records: PersonalRecord[];
}

type ExerciseInput = Pick<Exercise, "name" | "muscle_group" | "bodyweight" | "notes" | "active">;

export const trainingApi = {
  overview: () => get<Overview>("/api/training/overview"),
  exercises: () => get<Exercise[]>("/api/training/exercises"),
  createExercise: (body: ExerciseInput) =>
    request<Exercise>("POST", "/api/training/exercises", { body }),
  updateExercise: (id: number, body: ExerciseInput) =>
    request<Exercise>("PUT", `/api/training/exercises/${id}`, { body }),
  progress: (id: number) => get<ExerciseProgress>(`/api/training/exercises/${id}/progress`),
  workouts: (limit = 30, offset = 0) => get<Workout[]>("/api/training/workouts", { limit, offset }),
  workout: (id: number) => get<Workout>(`/api/training/workouts/${id}`),
  lastByTitle: (title: string) =>
    get<Workout | null>(`/api/training/workouts/last/${encodeURIComponent(title)}`),
  saveWorkout: (body: WorkoutInput, id?: number) =>
    id
      ? request<Saved>("PUT", `/api/training/workouts/${id}`, { body })
      : request<Saved>("POST", "/api/training/workouts", { body }),
  deleteWorkout: (id: number) => request<void>("DELETE", `/api/training/workouts/${id}`),
  createGoal: (body: { exercise_id: number; target_weight_g: number; target_reps: number }) =>
    request<LoadGoal>("POST", "/api/training/goals", { body }),
  deleteGoal: (id: number) => request<void>("DELETE", `/api/training/goals/${id}`),
  setWeeklyTarget: (weekly_target: number) =>
    request<{ weekly_target: number }>("PUT", "/api/training/settings", {
      body: { weekly_target },
    }),
};

/** 62500 -> "62,5 kg" */
export function formatKg(grams: number): string {
  const kg = grams / 1000;
  return `${kg.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} kg`;
}

/** 1234567 g -> "1,2 t" (volume) */
export function formatTonnes(grams: number): string {
  const t = grams / 1_000_000;
  return t >= 1 ? `${t.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} t` : formatKg(grams);
}

/** "62,5" or "62.5" -> 62500; empty -> 0 */
export function parseKg(text: string): number {
  const value = Number(text.replace(",", ".").trim() || "0");
  return Number.isFinite(value) && value >= 0 ? Math.round(value * 1000) : 0;
}
