import { useQuery } from "@tanstack/react-query";
import { Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { formatKg, trainingApi, type Workout } from "./api";

/** Best working set of each exercise in a workout, e.g. "Supino: 60 kg × 8". */
function exerciseLines(w: Workout): { name: string; sets: number; best: string }[] {
  const byExercise = new Map<string, { sets: number; weight: number; reps: number }>();
  for (const s of w.sets) {
    if (s.warmup) continue;
    const cur = byExercise.get(s.exercise) ?? { sets: 0, weight: -1, reps: 0 };
    cur.sets += 1;
    if (s.weight_g > cur.weight || (s.weight_g === cur.weight && s.reps > cur.reps)) {
      cur.weight = s.weight_g;
      cur.reps = s.reps;
    }
    byExercise.set(s.exercise, cur);
  }
  return [...byExercise].map(([name, v]) => ({
    name,
    sets: v.sets,
    best: v.weight > 0 ? `${formatKg(v.weight)} × ${v.reps}` : `${v.reps} reps`,
  }));
}

/** "Hoje": the workout done today, or the week's progress and a shortcut to log one. */
export function TrainingDay() {
  const today = toISODate(new Date());
  const overview = useQuery({ queryKey: ["training", "overview"], queryFn: trainingApi.overview });
  const o = overview.data;
  if (!o) return <Empty>Carregando…</Empty>;
  const done = o.demo ? [] : o.recent.filter((w) => w.date === today);
  const left = Math.max(0, o.streak.target - o.streak.this_week);
  const week = `${o.streak.this_week}/${o.streak.target} treinos na semana`;
  if (!done.length)
    return (
      <div className="space-y-2 text-sm">
        <p className="text-slate-600">Nenhum treino registrado hoje.</p>
        <p className="text-xs text-slate-500">
          {week}. {left ? `Faltam ${left} para a meta.` : "Meta da semana batida! 💪"}
        </p>
        <a className="inline-block text-teal-700 hover:underline" href="#/treino/registrar">
          Registrar treino →
        </a>
      </div>
    );
  return (
    <div className="space-y-3 text-sm">
      {done.map((w) => (
        <div key={w.id}>
          <p className="font-medium">
            {w.title}
            <span className="ml-2 text-xs font-normal text-slate-500">
              {w.exercises} exercícios
              {w.duration_min ? ` · ${w.duration_min} min` : ""}
            </span>
          </p>
          <ul className="mt-1 divide-y divide-slate-100">
            {exerciseLines(w).map((line) => (
              <li key={line.name} className="flex justify-between gap-3 py-1">
                <span className="truncate">{line.name}</span>
                <span className="shrink-0 tabular-nums text-slate-600">
                  {line.sets}× · melhor {line.best}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-xs text-slate-500">{week}.</p>
    </div>
  );
}
