import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toISODate } from "../../lib/dates";
import { MOODS, journalApi } from "./api";

export function JournalToday() {
  const qc = useQueryClient();
  const today = toISODate(new Date());
  const view = useQuery({
    queryKey: ["journal", "day", today],
    queryFn: () => journalApi.day(today),
  });
  const setMood = useMutation({
    mutationFn: (mood: number) => {
      const e = view.data?.entry;
      return journalApi.save(today, {
        mood,
        energy: e?.energy ?? null,
        text: e?.text ?? "",
        tags: e?.tags ?? [],
      });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["journal"] }),
  });
  const entry = view.data?.entry;
  return (
    <div className="space-y-3 text-sm">
      <p className="text-slate-600">Como você está hoje?</p>
      <div className="flex gap-2">
        {MOODS.map((m) => (
          <button
            key={m.value}
            type="button"
            title={m.label}
            aria-label={m.label}
            aria-pressed={entry?.mood === m.value}
            onClick={() => setMood.mutate(m.value)}
            className={`h-10 w-10 rounded-xl text-xl transition ${
              entry?.mood === m.value ? "bg-teal-100 ring-2 ring-teal-600" : "hover:bg-slate-100"
            }`}
          >
            {m.emoji}
          </button>
        ))}
      </div>
      <p className="text-xs text-slate-500 italic">{view.data?.prompt}</p>
      <a className="inline-block text-teal-700 hover:underline" href="#/diario">
        {entry?.text ? "Continuar escrevendo →" : "Escrever no diário →"}
      </a>
    </div>
  );
}
