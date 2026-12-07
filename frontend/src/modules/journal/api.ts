import { get, request } from "../../lib/http";

export interface Entry {
  day: string;
  mood: number | null;
  energy: number | null;
  text: string;
  tags: string[];
  words: number;
}

export interface DayView {
  day: string;
  entry: Entry | null;
  prompt: string;
  on_this_day: [string, Entry][];
}

export interface JournalStats {
  days: [string, number | null, number | null][];
  entries: number;
  average_mood: number | null;
  average_energy: number | null;
  streak: number;
  total_entries: number;
  top_tags: [string, number][];
  mood_by_weekday: (number | null)[];
}

export const journalApi = {
  day: (day: string) => get<DayView>(`/api/journal/day/${day}`),
  save: (day: string, body: Omit<Entry, "day" | "words">) =>
    request<Entry>("PUT", `/api/journal/day/${day}`, { body }),
  remove: (day: string) => request<void>("DELETE", `/api/journal/day/${day}`),
  entries: (params: { q?: string; tag?: string; limit?: number }) =>
    get<Entry[]>("/api/journal/entries", params),
  stats: (days = 30) => get<JournalStats>("/api/journal/stats", { days }),
};

export const MOODS = [
  { value: 1, emoji: "😞", label: "Péssimo" },
  { value: 2, emoji: "🙁", label: "Ruim" },
  { value: 3, emoji: "😐", label: "Ok" },
  { value: 4, emoji: "🙂", label: "Bom" },
  { value: 5, emoji: "😄", label: "Ótimo" },
];

/** "trabalho, #foco  treino" -> ["trabalho", "foco", "treino"] */
export function parseTags(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,\s]+/)
        .map((t) => t.replace(/^#/, "").trim().toLowerCase())
        .filter(Boolean),
    ),
  ];
}
