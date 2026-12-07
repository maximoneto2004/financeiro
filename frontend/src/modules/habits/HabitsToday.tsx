import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Empty } from "../../components/ui";
import { habitsApi, type Habit } from "./api";

/** Today's habits with one-tap check-ins. Used on the habits page and on "Hoje". */
export function HabitsToday({ habits, compact = false }: { habits: Habit[]; compact?: boolean }) {
  const qc = useQueryClient();
  const checkin = useMutation({
    mutationFn: ({ id, count }: { id: number; count: number }) => habitsApi.checkin(id, count),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["habits"] }),
  });
  const today = habits.filter((h) => h.active && h.scheduled_today);
  if (!today.length) return <Empty>Nenhum hábito para hoje.</Empty>;
  const done = today.filter((h) => h.done_today).length;
  return (
    <div>
      {!compact && (
        <p className="mb-3 text-sm text-slate-500">
          {done} de {today.length} feitos hoje
        </p>
      )}
      <ul className="divide-y divide-slate-100">
        {today.map((h) => {
          const set = (count: number) => checkin.mutate({ id: h.id, count: Math.max(0, count) });
          return (
            <li key={h.id} className="flex items-center gap-3 py-2.5">
              <span className="text-xl" aria-hidden>
                {h.icon}
              </span>
              <div className="min-w-0 flex-1">
                <p className={`truncate font-medium ${h.done_today ? "text-slate-400" : ""}`}>
                  {h.name}
                </p>
                <p className="text-xs text-slate-500">
                  {h.streak > 0 ? `🔥 ${h.streak} dia${h.streak > 1 ? "s" : ""}` : "Comece hoje"}
                  {h.target > 1 && ` · ${h.count_today}/${h.target} ${h.unit ?? ""}`}
                </p>
              </div>
              {!compact && <WeekDots days={h.last_days} target={h.target} />}
              {h.target > 1 ? (
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-label={`Tirar um de ${h.name}`}
                    className="h-8 w-8 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50"
                    onClick={() => set(h.count_today - 1)}
                    disabled={h.count_today === 0}
                  >
                    −
                  </button>
                  <button
                    type="button"
                    aria-label={`Somar um em ${h.name}`}
                    className={`h-8 min-w-12 rounded-lg px-2 text-sm font-semibold tabular-nums ${
                      h.done_today ? "bg-emerald-600 text-white" : "bg-teal-700 text-white"
                    }`}
                    onClick={() => set(h.count_today + 1)}
                  >
                    +1
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  aria-pressed={h.done_today}
                  aria-label={h.done_today ? `Desmarcar ${h.name}` : `Marcar ${h.name}`}
                  className={`flex h-8 w-8 items-center justify-center rounded-full border-2 text-sm font-bold transition ${
                    h.done_today
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-slate-300 text-transparent hover:border-teal-600"
                  }`}
                  onClick={() => set(h.done_today ? 0 : 1)}
                >
                  ✓
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function WeekDots({ days, target }: { days: number[]; target: number }) {
  return (
    <div className="hidden gap-1 sm:flex" aria-label="Últimos 7 dias">
      {days.map((count, i) => (
        <span
          key={i}
          className={`h-2.5 w-2.5 rounded-full ${
            count < 0
              ? "bg-slate-100"
              : count >= target
                ? "bg-emerald-500"
                : count > 0
                  ? "bg-emerald-200"
                  : "bg-slate-200"
          }`}
        />
      ))}
    </div>
  );
}
