import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, Empty, StatCard } from "../../components/ui";
import { formatDate } from "../../lib/format";
import { formatKg, formatTonnes, trainingApi, type Exercise } from "./api";

const SERIES_1 = "#257de0";
const SERIES_2 = "#f47230";
const GRID = "#e2e8f0";
const AXIS = "#64748b";

function selectedId(): number | null {
  const id = new URLSearchParams(window.location.hash.split("?")[1]).get("id");
  return id ? Number(id) : null;
}

export function ExercisesPage() {
  const exercises = useQuery({ queryKey: ["training-exercises"], queryFn: trainingApi.exercises });
  const [selected, setSelected] = useState<number | null>(selectedId);
  const list = exercises.data ?? [];
  const groups = [...new Set(list.map((e) => e.muscle_group))];

  return (
    <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
      <div className="space-y-4">
        <Card title="Exercícios">
          {groups.map((g) => (
            <div key={g} className="mb-3">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{g}</p>
              <ul className="mt-1 text-sm">
                {list
                  .filter((e) => e.muscle_group === g)
                  .map((e) => (
                    <li key={e.id}>
                      <button
                        className={`flex w-full justify-between rounded px-2 py-1 text-left hover:bg-slate-50 ${
                          selected === e.id ? "bg-teal-50 text-teal-800" : ""
                        } ${e.active ? "" : "text-slate-400"}`}
                        onClick={() => setSelected(e.id)}
                      >
                        <span>{e.name}</span>
                        {e.workouts > 0 && (
                          <span className="text-xs text-slate-400">{e.workouts}</span>
                        )}
                      </button>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </Card>
        <NewExercise groups={groups} onCreated={setSelected} />
      </div>
      {selected ? (
        <ProgressView id={selected} exercise={list.find((e) => e.id === selected)} />
      ) : (
        <Card>
          <Empty>Escolha um exercício para ver a evolução de carga e volume.</Empty>
        </Card>
      )}
    </div>
  );
}

function ProgressView({ id, exercise }: { id: number; exercise: Exercise | undefined }) {
  const queryClient = useQueryClient();
  const progress = useQuery({
    queryKey: ["training-progress", id],
    queryFn: () => trainingApi.progress(id),
  });
  const toggle = useMutation({
    mutationFn: (ex: Exercise) => trainingApi.updateExercise(ex.id, { ...ex, active: !ex.active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["training-exercises"] }),
  });
  const data = progress.data;
  if (!data) return <Empty>Carregando…</Empty>;
  const bodyweightOnly = data.exercise.bodyweight && data.best_weight_g === 0;
  const points = data.points.map((p) => ({
    label: formatDate(p.date).slice(0, 5),
    carga: p.top_weight_g / 1000,
    estimado: p.best_e1rm_g / 1000,
    reps: p.top_reps,
    volume: p.volume_g / 1000,
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">{data.exercise.name}</h2>
        {exercise && (
          <Button variant="ghost" onClick={() => toggle.mutate(exercise)}>
            {exercise.active ? "Esconder da lista de treino" : "Mostrar na lista de treino"}
          </Button>
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label={bodyweightOnly ? "Mais repetições" : "Maior carga"}
          value={
            bodyweightOnly
              ? `${Math.max(0, ...data.points.map((p) => p.top_reps))} reps`
              : formatKg(data.best_weight_g)
          }
        />
        {!bodyweightOnly && (
          <StatCard
            label="1RM estimado"
            value={formatKg(data.best_e1rm_g)}
            hint="Fórmula de Epley a partir da melhor série"
          />
        )}
        <StatCard label="Treinos com ele" value={String(data.points.length)} />
      </div>
      {points.length === 0 ? (
        <Card>
          <Empty>Ainda não há séries registradas deste exercício.</Empty>
        </Card>
      ) : (
        <Card title={bodyweightOnly ? "Repetições por treino" : "Evolução da carga"}>
          <div className="h-64" role="img" aria-label="Evolução por treino">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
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
                  width={40}
                  domain={["auto", "auto"]}
                />
                <Tooltip
                  formatter={(value) =>
                    bodyweightOnly ? `${String(value)} reps` : `${String(value)} kg`
                  }
                />
                <Legend />
                {bodyweightOnly ? (
                  <Line
                    type="monotone"
                    dataKey="reps"
                    name="Repetições"
                    stroke={SERIES_1}
                    strokeWidth={2}
                    dot={{ r: 4 }}
                  />
                ) : (
                  <>
                    <Line
                      type="monotone"
                      dataKey="carga"
                      name="Maior carga"
                      stroke={SERIES_1}
                      strokeWidth={2}
                      dot={{ r: 4 }}
                    />
                    <Line
                      type="monotone"
                      dataKey="estimado"
                      name="1RM estimado"
                      stroke={SERIES_2}
                      strokeWidth={2}
                      strokeDasharray="5 4"
                      dot={false}
                    />
                  </>
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
      {data.points.length > 0 && (
        <Card title="Histórico">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th className="pb-1 font-normal">Data</th>
                <th className="pb-1 font-normal">Melhor série</th>
                <th className="pb-1 text-right font-normal">Séries</th>
                <th className="pb-1 text-right font-normal">Volume</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...data.points].reverse().map((p) => {
                const record = data.records.find((r) => r.workout_id === p.workout_id);
                return (
                  <tr key={p.workout_id}>
                    <td className="py-1.5">{formatDate(p.date)}</td>
                    <td className="py-1.5">
                      {formatKg(p.top_weight_g)} x {p.top_reps}{" "}
                      {record && <Badge tone="amber">recorde</Badge>}
                    </td>
                    <td className="py-1.5 text-right tabular-nums">{p.sets}</td>
                    <td className="py-1.5 text-right tabular-nums">{formatTonnes(p.volume_g)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function NewExercise({ groups, onCreated }: { groups: string[]; onCreated: (id: number) => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [group, setGroup] = useState("");
  const [bodyweight, setBodyweight] = useState(false);
  const create = useMutation({
    mutationFn: () =>
      trainingApi.createExercise({
        name,
        muscle_group: group.trim() || "Outros",
        bodyweight,
        notes: null,
        active: true,
      }),
    onSuccess: (ex) => {
      setName("");
      void queryClient.invalidateQueries({ queryKey: ["training-exercises"] });
      onCreated(ex.id);
    },
  });
  return (
    <Card title="Novo exercício">
      <form
        className="space-y-2 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) create.mutate();
        }}
      >
        <input
          aria-label="Nome do exercício"
          placeholder="Nome"
          className="w-full rounded-lg border border-slate-200 px-2 py-1.5"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          aria-label="Grupo muscular"
          list="training-groups"
          placeholder="Grupo (ex.: Peito)"
          className="w-full rounded-lg border border-slate-200 px-2 py-1.5"
          value={group}
          onChange={(e) => setGroup(e.target.value)}
        />
        <datalist id="training-groups">
          {groups.map((g) => (
            <option key={g} value={g} />
          ))}
        </datalist>
        <label className="flex items-center gap-2 text-slate-600">
          <input
            type="checkbox"
            checked={bodyweight}
            onChange={(e) => setBodyweight(e.target.checked)}
          />
          Peso do corpo (carga = peso extra)
        </label>
        {create.error && <p className="text-rose-600">{create.error.message}</p>}
        <Button type="submit" disabled={create.isPending || !name.trim()}>
          Criar
        </Button>
      </form>
    </Card>
  );
}
