import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Donut } from "../../components/charts";
import { ProgressBar } from "../../components/Progress";
import { OTHERS, PALETTE } from "../../lib/chartTheme";
import { Collapsible, Badge, Button, Empty, StatCard } from "../../components/ui";
import { formatDate } from "../../lib/format";
import { formatKg, formatTonnes, parseKg, trainingApi, type Overview } from "./api";

const SERIES = "#257de0";
const GRID = "#e2e8f0";
const AXIS = "#64748b";

export function OverviewPage() {
  const overview = useQuery({ queryKey: ["training"], queryFn: trainingApi.overview });
  const data = overview.data;
  if (!data)
    return <Empty>{overview.isError ? "Não consegui carregar o treino." : "Carregando…"}</Empty>;
  const { streak } = data;
  const weekShare = Math.round((streak.this_week * 100) / streak.target);

  return (
    <div className="space-y-6">
      {data.demo && (
        <div className="rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
          Estes treinos são fictícios, só para mostrar a tela. Eles somem quando você registrar o
          primeiro treino de verdade.
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          Meta: <strong>{streak.target} treinos por semana</strong>
        </p>
        <a
          href="#/treino/registrar"
          className="rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800"
        >
          Registrar treino
        </a>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <p className="text-sm text-slate-500">Esta semana</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">
            {streak.this_week} de {streak.target}
          </p>
          <ProgressBar share={weekShare} className="mt-3" />
        </div>
        <StatCard
          label="Sequência"
          value={`${streak.current_weeks} ${streak.current_weeks === 1 ? "semana" : "semanas"}`}
          hint={`Melhor: ${streak.best_weeks} · semanas seguidas batendo a meta`}
        />
        <StatCard label="Treinos no mês" value={String(data.month_workouts)} />
        <StatCard
          label="Total levantado"
          value={formatTonnes(data.total_volume_g)}
          hint={`${data.total_workouts} treinos registrados`}
        />
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <WeeksCard data={data} />
        <MuscleCard data={data} />
      </div>
      <RecordsCard data={data} />
      <GoalsCard data={data} />
      <MedalsCard data={data} />
      <RecentCard data={data} />
      <WeeklyTargetCard current={streak.target} />
    </div>
  );
}

// Fixed color per muscle group (entity colors, validated palette order).
const MUSCLE_ORDER = ["Peito", "Costas", "Pernas", "Ombros", "Bíceps", "Tríceps", "Core"];

function MuscleCard({ data }: { data: Overview }) {
  const slices = data.muscle_split.map((m) => {
    const slot = MUSCLE_ORDER.indexOf(m.muscle_group);
    return {
      key: m.muscle_group,
      label: m.muscle_group,
      color: slot >= 0 ? PALETTE[slot] : OTHERS,
      cents: m.sets,
    };
  });
  const total = slices.reduce((sum, s) => sum + s.cents, 0);
  return (
    <Collapsible
      id="training:muscles"
      title="Séries por grupo muscular"
      summary={`${total} séries em 30 dias`}
    >
      <Donut
        slices={slices}
        centerLabel="séries (30 dias)"
        format={(n) => String(n)}
        emptyText="Nenhum treino nos últimos 30 dias."
      />
    </Collapsible>
  );
}

function WeeksCard({ data }: { data: Overview }) {
  const points = data.weeks.map((w) => ({
    label: formatDate(w.week).slice(0, 5),
    treinos: w.workouts,
    volume: w.volume_g,
  }));
  return (
    <Collapsible id="training:weeks" title="Treinos por semana">
      <div className="h-56" role="img" aria-label="Treinos por semana nas últimas 12 semanas">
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
              allowDecimals={false}
              tick={{ fill: AXIS, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={28}
            />
            <Tooltip
              formatter={(value, _name, item) => [
                `${String(value)} treinos · ${formatTonnes(Number(item.payload.volume))}`,
                "Semana",
              ]}
            />
            <Bar dataKey="treinos" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={28} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Collapsible>
  );
}

function RecordsCard({ data }: { data: Overview }) {
  return (
    <Collapsible id="training:records" title="Recordes recentes">
      {data.records.length === 0 ? (
        <Empty>Os recordes aparecem a partir do segundo treino de cada exercício.</Empty>
      ) : (
        <ul className="divide-y divide-slate-100 text-sm">
          {data.records.map((r) => (
            <li
              key={`${r.kind}-${r.exercise_id}-${r.date}`}
              className="flex items-center justify-between gap-3 py-2"
            >
              <div className="min-w-0">
                <a
                  className="font-medium hover:text-teal-700"
                  href={`#/treino/exercicios?id=${r.exercise_id}`}
                >
                  {r.exercise}
                </a>
                <p className="text-xs text-slate-500">
                  {r.label} · {formatDate(r.date)}
                </p>
              </div>
              <span className="font-semibold tabular-nums">{r.detail}</span>
            </li>
          ))}
        </ul>
      )}
    </Collapsible>
  );
}

function GoalsCard({ data }: { data: Overview }) {
  const queryClient = useQueryClient();
  const exercises = useQuery({ queryKey: ["training-exercises"], queryFn: trainingApi.exercises });
  const [exerciseId, setExerciseId] = useState("");
  const [weight, setWeight] = useState("");
  const [reps, setReps] = useState("1");
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["training"] });
  const create = useMutation({
    mutationFn: () =>
      trainingApi.createGoal({
        exercise_id: Number(exerciseId),
        target_weight_g: parseKg(weight),
        target_reps: Number(reps) || 1,
      }),
    onSuccess: () => {
      setWeight("");
      void refresh();
    },
  });
  const remove = useMutation({ mutationFn: trainingApi.deleteGoal, onSuccess: refresh });

  return (
    <Collapsible id="training:goals" title="Metas de carga">
      {data.goals.length === 0 && (
        <p className="mb-3 text-sm text-slate-600">
          Defina uma carga para perseguir, por exemplo supino 100 kg x 1.
        </p>
      )}
      <ul className="space-y-4">
        {data.goals.map((g) => (
          <li key={g.id}>
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span className="font-medium">
                {g.exercise}: {formatKg(g.target_weight_g)} x {g.target_reps}
              </span>
              <span className="flex items-center gap-2 text-slate-500">
                {g.achieved_at ? (
                  <Badge tone="green">conquistada em {formatDate(g.achieved_at)}</Badge>
                ) : (
                  `${g.share}% · melhor 1RM estimado ${formatKg(g.best_g)}`
                )}
                <button
                  className="text-xs text-slate-400 hover:text-rose-600"
                  onClick={() => remove.mutate(g.id)}
                >
                  remover
                </button>
              </span>
            </div>
            <ProgressBar share={g.share} className="mt-2" />
          </li>
        ))}
      </ul>
      <form
        className="mt-4 flex flex-wrap items-end gap-2 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          if (exerciseId && parseKg(weight) > 0) create.mutate();
        }}
      >
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Exercício</span>
          <select
            className="rounded-lg border border-slate-200 px-2 py-1.5"
            value={exerciseId}
            onChange={(e) => setExerciseId(e.target.value)}
          >
            <option value="">Escolha…</option>
            {exercises.data?.map((ex) => (
              <option key={ex.id} value={ex.id}>
                {ex.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Carga (kg)</span>
          <input
            className="w-24 rounded-lg border border-slate-200 px-2 py-1.5"
            inputMode="decimal"
            value={weight}
            onChange={(e) => setWeight(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-slate-500">Reps</span>
          <input
            className="w-16 rounded-lg border border-slate-200 px-2 py-1.5"
            inputMode="numeric"
            value={reps}
            onChange={(e) => setReps(e.target.value)}
          />
        </label>
        <Button type="submit" disabled={create.isPending}>
          Adicionar meta
        </Button>
      </form>
    </Collapsible>
  );
}

function MedalsCard({ data }: { data: Overview }) {
  const earned = data.medals.filter((m) => m.earned).length;
  return (
    <Collapsible
      id="training:medals"
      defaultOpen={false}
      summary={`${earned} de ${data.medals.length}`}
      title="Medalhas"
    >
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {data.medals.map((m) => (
          <li
            key={m.key}
            className={`rounded-lg border p-3 text-sm ${
              m.earned ? "border-amber-300 bg-amber-50" : "border-slate-200 text-slate-500"
            }`}
          >
            <p className="font-medium">
              <span aria-hidden>{m.earned ? "🏅 " : "○ "}</span>
              {m.name}
            </p>
            <p className="text-xs">{m.description}</p>
            {!m.earned && <ProgressBar share={m.progress} tone="amber" className="mt-2" />}
          </li>
        ))}
      </ul>
    </Collapsible>
  );
}

function RecentCard({ data }: { data: Overview }) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: trainingApi.deleteWorkout,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["training"] }),
  });
  return (
    <Collapsible id="training:recent" title="Últimos treinos">
      {data.recent.length === 0 ? (
        <Empty>Nenhum treino ainda.</Empty>
      ) : (
        <ul className="divide-y divide-slate-100 text-sm">
          {data.recent.map((w) => (
            <li key={w.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <p className="font-medium">
                  {w.title} · {formatDate(w.date)}
                </p>
                <p className="truncate text-xs text-slate-500">
                  {[...new Set(w.sets.map((s) => s.exercise))].join(", ")}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <span className="tabular-nums text-slate-600">{formatTonnes(w.volume_g)}</span>
                <a className="text-teal-700" href={`#/treino/registrar?id=${w.id}`}>
                  editar
                </a>
                <button
                  className="text-slate-400 hover:text-rose-600"
                  onClick={() => remove.mutate(w.id)}
                >
                  apagar
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Collapsible>
  );
}

function WeeklyTargetCard({ current }: { current: number }) {
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: trainingApi.setWeeklyTarget,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["training"] }),
  });
  return (
    <Collapsible
      id="training:target"
      defaultOpen={false}
      summary={`${current} por semana`}
      title="Meta semanal"
    >
      <label className="flex items-center gap-3 text-sm text-slate-600">
        Treinos por semana
        <select
          className="rounded-lg border border-slate-200 px-2 py-1.5"
          value={current}
          onChange={(e) => save.mutate(Number(e.target.value))}
        >
          {[1, 2, 3, 4, 5, 6, 7].map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>
      </label>
    </Collapsible>
  );
}
