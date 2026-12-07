import { useQuery } from "@tanstack/react-query";
import { Empty } from "../../components/ui";
import { formatDate } from "../../lib/format";
import { trainingApi } from "./api";

export function TrainingToday() {
  const overview = useQuery({ queryKey: ["training", "overview"], queryFn: trainingApi.overview });
  const o = overview.data;
  if (!o) return <Empty>Carregando…</Empty>;
  const last = o.recent[0];
  const left = Math.max(0, o.streak.target - o.streak.this_week);
  return (
    <div className="space-y-2 text-sm">
      <p className="text-2xl font-semibold tabular-nums">
        {o.streak.this_week}/{o.streak.target}
        <span className="ml-2 text-sm font-normal text-slate-500">treinos nesta semana</span>
      </p>
      <p className="text-slate-600">
        {left ? `Faltam ${left} para a meta da semana.` : "Meta da semana batida! 💪"}
        {o.streak.current_weeks > 0 && ` Sequência: ${o.streak.current_weeks} semana(s).`}
      </p>
      {last && (
        <p className="text-xs text-slate-500">
          Último: {last.title} em {formatDate(last.date)}
          {o.demo && " (demonstração)"}
        </p>
      )}
      <a className="inline-block text-sm text-teal-700 hover:underline" href="#/treino/registrar">
        Registrar treino →
      </a>
    </div>
  );
}
