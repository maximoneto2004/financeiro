import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Collapsible, Button, Empty, StatCard } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { formatDate } from "../../lib/format";
import { grams, nutritionApi, type Goals } from "./api";

const SERIES = "#257de0";
const GRID = "#e2e8f0";
const AXIS = "#64748b";

export function HistoryPage() {
  const today = toISODate(new Date());
  const summary = useQuery({
    queryKey: ["nutrition-summary", today, 30],
    queryFn: () => nutritionApi.summary(today, 30),
  });
  const data = summary.data;
  if (!data) return <Empty>Carregando…</Empty>;
  const avg = data.averages;
  const points = data.days.map((d) => ({ label: formatDate(d.date).slice(0, 5), kcal: d.kcal }));

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Dias registrados (30)" value={String(data.days.length)} />
        <StatCard
          label="Sequência"
          value={`${data.streak_days} ${data.streak_days === 1 ? "dia" : "dias"}`}
          hint="dias seguidos com registro"
        />
        <StatCard
          label="Média de calorias"
          value={avg ? `${avg.kcal} kcal` : "-"}
          hint={data.goals.kcal ? `meta ${data.goals.kcal} kcal` : undefined}
        />
        <StatCard
          label="Média de proteína"
          value={avg ? grams(avg.protein_dg) : "-"}
          hint={data.goals.protein_g ? `meta ${data.goals.protein_g} g` : undefined}
        />
      </div>
      <Collapsible id="nutrition:history" title="Calorias por dia (últimos 30 dias)">
        {points.length === 0 ? (
          <Empty>Nenhum dia registrado ainda.</Empty>
        ) : (
          <div className="h-64" role="img" aria-label="Calorias por dia">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fill: AXIS, fontSize: 12 }}
                  tickLine={false}
                  axisLine={{ stroke: GRID }}
                />
                <YAxis
                  tick={{ fill: AXIS, fontSize: 12 }}
                  tickLine={false}
                  axisLine={false}
                  width={44}
                  domain={[0, (max: number) => Math.max(max, (data.goals.kcal ?? 0) * 1.1)]}
                />
                <Tooltip formatter={(v) => [`${String(v)} kcal`, "Calorias"]} />
                {data.goals.kcal && (
                  <ReferenceLine
                    y={data.goals.kcal}
                    stroke={AXIS}
                    strokeDasharray="4 4"
                    label={{ value: "meta", fill: AXIS, fontSize: 11, position: "right" }}
                  />
                )}
                <Bar dataKey="kcal" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={24} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Collapsible>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <GoalsForm goals={data.goals} />
        <CustomFoodForm />
      </div>
    </div>
  );
}

function GoalsForm({ goals }: { goals: Goals }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    kcal: goals.kcal?.toString() ?? "",
    protein_g: goals.protein_g?.toString() ?? "",
    carbs_g: goals.carbs_g?.toString() ?? "",
    fat_g: goals.fat_g?.toString() ?? "",
  });
  const save = useMutation({
    mutationFn: () =>
      nutritionApi.setGoals({
        kcal: Number(form.kcal) || null,
        protein_g: Number(form.protein_g) || null,
        carbs_g: Number(form.carbs_g) || null,
        fat_g: Number(form.fat_g) || null,
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["nutrition-summary"] }),
  });
  const fields: [keyof typeof form, string][] = [
    ["kcal", "Calorias (kcal)"],
    ["protein_g", "Proteína (g)"],
    ["carbs_g", "Carboidrato (g)"],
    ["fat_g", "Gordura (g)"],
  ];
  return (
    <Collapsible id="nutrition:goals" defaultOpen={false} title="Metas diárias">
      <div className="grid grid-cols-2 gap-3 text-sm">
        {fields.map(([key, label]) => (
          <label key={key} className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">{label}</span>
            <input
              inputMode="numeric"
              className="rounded-lg border border-slate-200 px-2 py-1.5"
              value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <Button className="mt-3" disabled={save.isPending} onClick={() => save.mutate()}>
        Salvar metas
      </Button>
      {save.isSuccess && <span className="ml-3 text-sm text-emerald-700">Salvo.</span>}
    </Collapsible>
  );
}

function CustomFoodForm() {
  const queryClient = useQueryClient();
  const empty = { name: "", kcal: "", protein: "", carbs: "", fat: "", fiber: "", portion: "" };
  const [form, setForm] = useState(empty);
  const num = (v: string) => Number(v.replace(",", ".")) || 0;
  const create = useMutation({
    mutationFn: () =>
      nutritionApi.createFood({
        name: form.name,
        kcal: Math.round(num(form.kcal)),
        protein_g: num(form.protein),
        carbs_g: num(form.carbs),
        fat_g: num(form.fat),
        fiber_g: num(form.fiber),
        portion_grams: form.portion ? Math.round(num(form.portion)) : null,
      }),
    onSuccess: () => {
      setForm(empty);
      void queryClient.invalidateQueries({ queryKey: ["nutrition-foods"] });
    },
  });
  const fields: [keyof typeof form, string][] = [
    ["kcal", "kcal"],
    ["protein", "Proteína (g)"],
    ["carbs", "Carboidrato (g)"],
    ["fat", "Gordura (g)"],
    ["fiber", "Fibra (g)"],
    ["portion", "Porção (g, opcional)"],
  ];
  return (
    <Collapsible id="nutrition:custom-foods" defaultOpen={false} title="Meus alimentos">
      <p className="mb-3 text-xs text-slate-500">
        Para o que não está na tabela TACO (whey, barra de proteína, receita da casa). Valores por
        100 g, do rótulo.
      </p>
      <input
        aria-label="Nome do alimento"
        placeholder="Nome"
        className="mb-2 w-full rounded-lg border border-slate-200 px-2 py-1.5 text-sm"
        value={form.name}
        onChange={(e) => setForm({ ...form, name: e.target.value })}
      />
      <div className="grid grid-cols-3 gap-2 text-sm">
        {fields.map(([key, label]) => (
          <label key={key} className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">{label}</span>
            <input
              inputMode="decimal"
              className="rounded-lg border border-slate-200 px-2 py-1.5"
              value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            />
          </label>
        ))}
      </div>
      {create.error && <p className="mt-2 text-sm text-rose-600">{create.error.message}</p>}
      <Button
        className="mt-3"
        disabled={!form.name.trim() || !form.kcal || create.isPending}
        onClick={() => create.mutate()}
      >
        Criar alimento
      </Button>
      {create.isSuccess && <span className="ml-3 text-sm text-emerald-700">Criado.</span>}
    </Collapsible>
  );
}
