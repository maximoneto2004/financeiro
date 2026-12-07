import { useQuery } from "@tanstack/react-query";
import { ProgressBar } from "../../components/Progress";
import { Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { nutritionApi } from "./api";

export function NutritionToday() {
  const today = toISODate(new Date());
  const summary = useQuery({
    queryKey: ["nutrition", "summary", today, 7],
    queryFn: () => nutritionApi.summary(today, 7),
  });
  const s = summary.data;
  if (!s) return <Empty>Carregando…</Empty>;
  const kcal = s.today?.kcal ?? 0;
  const protein = Math.round((s.today?.protein_dg ?? 0) / 10);
  const goal = s.goals.kcal;
  return (
    <div className="space-y-2 text-sm">
      <p className="text-2xl font-semibold tabular-nums">
        {kcal.toLocaleString("pt-BR")}
        <span className="ml-1 text-sm font-normal text-slate-500">
          {goal ? `de ${goal.toLocaleString("pt-BR")} kcal` : "kcal hoje"}
        </span>
      </p>
      {goal ? (
        <ProgressBar share={(kcal / goal) * 100} tone={kcal > goal * 1.1 ? "amber" : "teal"} />
      ) : null}
      <p className="text-slate-600">
        Proteína: {protein} g{s.goals.protein_g ? ` de ${s.goals.protein_g} g` : ""}
      </p>
      <a className="inline-block text-sm text-teal-700 hover:underline" href="#/alimentacao">
        {kcal ? "Adicionar refeição →" : "Contar o que comi →"}
      </a>
    </div>
  );
}
