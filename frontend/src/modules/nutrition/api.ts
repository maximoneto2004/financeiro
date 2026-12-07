import { get, request } from "../../lib/http";

export type Meal = "breakfast" | "lunch" | "snack" | "dinner" | "other";

export const MEALS: { key: Meal; label: string }[] = [
  { key: "breakfast", label: "Café da manhã" },
  { key: "lunch", label: "Almoço" },
  { key: "snack", label: "Lanche" },
  { key: "dinner", label: "Jantar" },
  { key: "other", label: "Outros" },
];

export interface Food {
  id: number;
  name: string;
  category: string;
  custom: boolean;
  kcal: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  fiber_g: number;
  measures: [string, number][];
}

export interface InterpretedItem {
  said: string;
  quantity: number;
  unit: string;
  meal: Meal;
  grams: number;
  grams_source: "measure" | "estimate" | "default";
  food: Food | null;
  alternatives: Food[];
}

export interface Entry {
  id: number;
  date: string;
  meal: Meal;
  taco_id: number | null;
  custom_food_id: number | null;
  name: string;
  grams: number;
  kcal: number;
  protein_dg: number;
  carbs_dg: number;
  fat_dg: number;
  fiber_dg: number;
  said: string | null;
}

export interface EntryInput {
  date: string;
  meal: Meal;
  taco_id: number | null;
  custom_food_id: number | null;
  grams: number;
  said: string | null;
}

export interface Goals {
  kcal: number | null;
  protein_g: number | null;
  carbs_g: number | null;
  fat_g: number | null;
}

export interface DayTotals {
  date: string;
  kcal: number;
  protein_dg: number;
  carbs_dg: number;
  fat_dg: number;
  fiber_dg: number;
  entries: number;
}

export interface Summary {
  goals: Goals;
  today: DayTotals | null;
  days: DayTotals[];
  averages: DayTotals | null;
  streak_days: number;
}

export interface Status {
  transcriber: "local" | "openai" | null;
  transcriber_local: boolean;
  ai_provider: string | null;
  ai_model: string | null;
  ai_local: boolean;
}

export const nutritionApi = {
  status: () => get<Status>("/api/nutrition/status"),
  searchFoods: (q: string) => get<Food[]>("/api/nutrition/foods", { q }),
  transcribe: (content_base64: string, mime_type: string) =>
    request<{ text: string }>("POST", "/api/nutrition/transcribe", {
      body: { content_base64, mime_type },
    }),
  interpret: (text: string) =>
    request<InterpretedItem[]>("POST", "/api/nutrition/interpret", { body: { text } }),
  entries: (day: string) => get<Entry[]>("/api/nutrition/entries", { day }),
  addEntries: (items: EntryInput[]) =>
    request<Entry[]>("POST", "/api/nutrition/entries", { body: items }),
  updateEntry: (id: number, body: EntryInput) =>
    request<Entry>("PUT", `/api/nutrition/entries/${id}`, { body }),
  deleteEntry: (id: number) => request<void>("DELETE", `/api/nutrition/entries/${id}`),
  summary: (day: string, days = 30) => get<Summary>("/api/nutrition/summary", { day, days }),
  setGoals: (goals: Goals) => request<Goals>("PUT", "/api/nutrition/goals", { body: goals }),
  createFood: (body: {
    name: string;
    kcal: number;
    protein_g: number;
    carbs_g: number;
    fat_g: number;
    fiber_g: number;
    portion_grams: number | null;
  }) => request<Food>("POST", "/api/nutrition/custom-foods", { body }),
};

/** Nutrients of `grams` of a food (values per 100 g). */
export function scaled(food: Food, grams: number) {
  const f = grams / 100;
  return {
    kcal: Math.round(food.kcal * f),
    protein: food.protein_g * f,
    carbs: food.carbs_g * f,
    fat: food.fat_g * f,
  };
}

export function grams(dg: number): string {
  return `${Math.round(dg / 10)} g`;
}

export function toEntryInput(food: Food, meal: Meal, g: number, day: string, said: string | null) {
  return {
    date: day,
    meal,
    taco_id: food.custom ? null : food.id,
    custom_food_id: food.custom ? food.id : null,
    grams: Math.max(1, Math.round(g)),
    said,
  } satisfies EntryInput;
}
