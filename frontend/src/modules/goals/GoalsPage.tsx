import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatDate } from "../../lib/format";
import {
  PACE,
  daysLeftLabel,
  formatValue,
  goalsApi,
  type Goal,
  type GoalInput,
  type GoalKind,
  type GoalStatus,
} from "./api";

const SERIES = "#257de0";
const GRID = "#e2e8f0";
const AXIS = "#64748b";

const KINDS: { value: GoalKind; label: string; hint: string }[] = [
  { value: "milestones", label: "Etapas", hint: "Uma lista de passos até chegar lá" },
  {
    value: "number",
    label: "Número",
    hint: "Sair de um valor e chegar em outro (km, kg, livros…)",
  },
  { value: "single", label: "Única", hint: "Feita ou não feita" },
];

export function GoalsPage() {
  const goals = useQuery({ queryKey: ["life-goals"], queryFn: goalsApi.list });
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Goal | null>(null);
  const [showClosed, setShowClosed] = useState(false);
  const list = goals.data ?? [];
  const active = list.filter((g) => g.status === "active");
  const closed = list.filter((g) => g.status !== "active");
  const done = list.filter((g) => g.status === "done").length;

  return (
    <div className="space-y-6">
      {list.some((g) => g.demo) && (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Estas metas são de demonstração. Crie a sua primeira meta e elas somem.
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          {active.length} meta{active.length === 1 ? "" : "s"} em andamento · {done} concluída
          {done === 1 ? "" : "s"}
        </p>
        <Button
          onClick={() => {
            setEditing(null);
            setCreating(true);
          }}
        >
          Nova meta
        </Button>
      </div>
      {(creating || editing) && (
        <GoalForm
          key={editing?.id ?? "new"}
          goal={editing}
          onClose={() => {
            setCreating(false);
            setEditing(null);
          }}
        />
      )}
      {goals.isLoading ? (
        <Empty>Carregando…</Empty>
      ) : active.length === 0 ? (
        <Card>
          <Empty>Nenhuma meta em andamento. O que você quer conquistar?</Empty>
        </Card>
      ) : (
        <div className="grid gap-6 xl:grid-cols-2">
          {active.map((g) => (
            <GoalCard key={g.id} goal={g} onEdit={() => setEditing(g)} />
          ))}
        </div>
      )}
      {closed.length > 0 && (
        <Card
          title={`Concluídas e arquivadas (${closed.length})`}
          action={
            <Button variant="ghost" onClick={() => setShowClosed(!showClosed)}>
              {showClosed ? "Esconder" : "Mostrar"}
            </Button>
          }
        >
          {showClosed && <ClosedList goals={closed} />}
        </Card>
      )}
    </div>
  );
}

function useGoalMutation<T>(fn: (arg: T) => Promise<unknown>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["life-goals"] }),
  });
}

function GoalCard({ goal, onEdit }: { goal: Goal; onEdit: () => void }) {
  const pace = PACE[goal.pace];
  const percent = Math.round(goal.share * 100);
  const status = useGoalMutation((s: GoalStatus) => goalsApi.setStatus(goal.id, s));
  const left = daysLeftLabel(goal.days_left);
  return (
    <Card
      title={
        <span>
          {goal.title}
          <span className="ml-2 align-middle text-xs font-normal text-slate-500">{goal.area}</span>
        </span>
      }
      action={pace.label ? <Badge tone={pace.tone}>{pace.label}</Badge> : undefined}
    >
      {goal.why && <p className="-mt-1 mb-3 text-sm text-slate-500 italic">{goal.why}</p>}
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-2xl font-semibold tabular-nums">{percent}%</span>
        <span className="text-slate-500">
          {goal.target_date ? `até ${formatDate(goal.target_date)}` : "sem prazo"}
          {left && ` · ${left}`}
        </span>
      </div>
      <div className="relative mt-2">
        <div
          className="h-2.5 overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
          aria-valuenow={percent}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div className="h-full rounded-full bg-teal-600" style={{ width: `${percent}%` }} />
        </div>
        {goal.expected !== null && goal.expected > 0 && goal.expected < 1 && (
          <span
            className="absolute -top-1 h-4.5 w-0.5 rounded bg-slate-500"
            style={{ left: `${goal.expected * 100}%` }}
            title={`Esperado até hoje: ${Math.round(goal.expected * 100)}%`}
          />
        )}
      </div>
      {goal.expected !== null && goal.expected > 0 && goal.expected < 1 && (
        <p className="mt-1 text-xs text-slate-400">
          Traço = onde você deveria estar hoje ({Math.round(goal.expected * 100)}%)
        </p>
      )}

      <div className="mt-4">
        {goal.kind === "milestones" && <Milestones goal={goal} />}
        {goal.kind === "number" && <NumberProgress goal={goal} />}
        {goal.kind === "single" && (
          <Button onClick={() => status.mutate("done")}>Marcar como feita</Button>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-3 border-t border-slate-100 pt-3 text-xs">
        <button type="button" className="text-teal-700 hover:underline" onClick={onEdit}>
          Editar
        </button>
        {goal.kind !== "single" && (
          <button
            type="button"
            className="text-teal-700 hover:underline"
            onClick={() => status.mutate("done")}
          >
            Concluir
          </button>
        )}
        <button
          type="button"
          className="text-slate-500 hover:underline"
          onClick={() => status.mutate("paused")}
        >
          Pausar
        </button>
        <button
          type="button"
          className="text-slate-500 hover:underline"
          onClick={() => status.mutate("dropped")}
        >
          Desistir
        </button>
      </div>
    </Card>
  );
}

function Milestones({ goal }: { goal: Goal }) {
  const [title, setTitle] = useState("");
  const toggle = useGoalMutation(({ id, done }: { id: number; done: boolean }) =>
    goalsApi.toggleMilestone(goal.id, id, done),
  );
  const add = useGoalMutation((t: string) => goalsApi.addMilestone(goal.id, t));
  const remove = useGoalMutation((id: number) => goalsApi.removeMilestone(goal.id, id));
  const done = goal.milestones.filter((m) => m.done_on).length;
  return (
    <div>
      <p className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">
        Etapas · {done}/{goal.milestones.length}
      </p>
      <ul className="space-y-1">
        {goal.milestones.map((m) => (
          <li key={m.id} className="group flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-teal-700"
              checked={Boolean(m.done_on)}
              onChange={(e) => toggle.mutate({ id: m.id, done: e.target.checked })}
              aria-label={m.title}
            />
            <span className={`flex-1 ${m.done_on ? "text-slate-400 line-through" : ""}`}>
              {m.title}
            </span>
            {m.done_on && (
              <span className="text-xs text-slate-400">{formatDate(m.done_on).slice(0, 5)}</span>
            )}
            <button
              type="button"
              className="text-xs text-slate-300 opacity-0 group-hover:opacity-100 hover:text-rose-600"
              onClick={() => remove.mutate(m.id)}
              aria-label={`Remover ${m.title}`}
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
      <form
        className="mt-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (title.trim()) add.mutate(title, { onSuccess: () => setTitle("") });
        }}
      >
        <input
          className="flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
          placeholder="Nova etapa"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
        <Button variant="ghost" type="submit">
          Adicionar
        </Button>
      </form>
    </div>
  );
}

function NumberProgress({ goal }: { goal: Goal }) {
  const [value, setValue] = useState("");
  const record = useGoalMutation((v: number) => goalsApi.recordValue(goal.id, v));
  const points = goal.checkpoints.map((c) => ({
    day: formatDate(c.day).slice(0, 5),
    value: c.value,
  }));
  const parsed = Number(value.replace(",", "."));
  return (
    <div>
      <p className="text-sm text-slate-600">
        Agora: <strong>{formatValue(goal.current_value, goal.unit)}</strong> · de{" "}
        {formatValue(goal.start_value, goal.unit)} para{" "}
        <strong>{formatValue(goal.target_value, goal.unit)}</strong>
      </p>
      {points.length >= 2 && (
        <div className="mt-2 h-32" role="img" aria-label={`Evolução de ${goal.title}`}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis
                dataKey="day"
                tick={{ fill: AXIS, fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: GRID }}
              />
              <YAxis
                tick={{ fill: AXIS, fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={36}
                tickFormatter={(v: number) => formatValue(v)}
                domain={[
                  (min: number) => Math.min(min, goal.target_value ?? min),
                  (max: number) => Math.max(max, goal.target_value ?? max),
                ]}
              />
              {goal.target_value !== null && (
                <ReferenceLine y={goal.target_value} stroke={AXIS} strokeDasharray="4 4" />
              )}
              <Tooltip formatter={(v) => [formatValue(Number(v), goal.unit), "Valor"]} />
              <Line
                type="monotone"
                dataKey="value"
                stroke={SERIES}
                strokeWidth={2}
                dot={{ r: 4 }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      <form
        className="mt-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (value && !Number.isNaN(parsed))
            record.mutate(parsed, { onSuccess: () => setValue("") });
        }}
      >
        <input
          inputMode="decimal"
          className="w-32 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
          placeholder={`Novo valor${goal.unit ? ` (${goal.unit})` : ""}`}
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button variant="ghost" type="submit" disabled={!value || Number.isNaN(parsed)}>
          Registrar
        </Button>
      </form>
    </div>
  );
}

function ClosedList({ goals }: { goals: Goal[] }) {
  const status = useGoalMutation(({ id, s }: { id: number; s: GoalStatus }) =>
    goalsApi.setStatus(id, s),
  );
  const remove = useGoalMutation((id: number) => goalsApi.remove(id));
  const label: Record<GoalStatus, string> = {
    active: "",
    done: "🏆 concluída",
    paused: "pausada",
    dropped: "deixada de lado",
  };
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {goals.map((g) => (
        <li key={g.id} className="flex items-center gap-3 py-2">
          <span className="flex-1">{g.title}</span>
          <span className="text-xs text-slate-500">
            {label[g.status]}
            {g.done_on && ` em ${formatDate(g.done_on)}`}
          </span>
          <button
            type="button"
            className="text-xs text-teal-700 hover:underline"
            onClick={() => status.mutate({ id: g.id, s: "active" })}
          >
            Reativar
          </button>
          <button
            type="button"
            className="text-xs text-rose-600 hover:underline"
            onClick={() => {
              if (window.confirm(`Apagar "${g.title}"?`)) remove.mutate(g.id);
            }}
          >
            Apagar
          </button>
        </li>
      ))}
    </ul>
  );
}

function GoalForm({ goal, onClose }: { goal: Goal | null; onClose: () => void }) {
  const qc = useQueryClient();
  const areas = useQuery({ queryKey: ["life-goals", "areas"], queryFn: goalsApi.areas });
  const [form, setForm] = useState<GoalInput>(
    goal
      ? {
          title: goal.title,
          area: goal.area,
          why: goal.why,
          kind: goal.kind,
          start_value: goal.start_value,
          target_value: goal.target_value,
          unit: goal.unit,
          target_date: goal.target_date,
        }
      : {
          title: "",
          area: "Pessoal",
          why: null,
          kind: "milestones",
          start_value: null,
          target_value: null,
          unit: null,
          target_date: null,
        },
  );
  const [steps, setSteps] = useState("");
  const save = useMutation({
    mutationFn: () =>
      goal
        ? goalsApi.update(goal.id, form)
        : goalsApi.create({ ...form, milestones: steps.split("\n").filter((s) => s.trim()) }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["life-goals"] });
      onClose();
    },
  });
  const num = (v: string) => (v === "" ? null : Number(v.replace(",", ".")));
  const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2";
  return (
    <Card title={goal ? `Editar: ${goal.title}` : "Nova meta"}>
      <form
        className="grid gap-4 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label className="text-sm sm:col-span-2">
          <span className="text-slate-600">Meta</span>
          <input
            required
            className={input}
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="Ex.: Correr uma meia maratona"
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Área</span>
          <input
            list="goal-areas"
            className={input}
            value={form.area}
            onChange={(e) => setForm({ ...form, area: e.target.value })}
          />
          <datalist id="goal-areas">
            {(areas.data ?? []).map((a) => (
              <option key={a} value={a} />
            ))}
          </datalist>
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Prazo (opcional)</span>
          <input
            type="date"
            className={input}
            value={form.target_date ?? ""}
            onChange={(e) => setForm({ ...form, target_date: e.target.value || null })}
          />
        </label>
        <label className="text-sm sm:col-span-2">
          <span className="text-slate-600">Por quê? (opcional, te lembra do motivo)</span>
          <input
            className={input}
            value={form.why ?? ""}
            onChange={(e) => setForm({ ...form, why: e.target.value || null })}
          />
        </label>
        <fieldset className="text-sm sm:col-span-2">
          <legend className="text-slate-600">Como medir</legend>
          <div className="mt-1 grid gap-2 sm:grid-cols-3">
            {KINDS.map((k) => (
              <label
                key={k.value}
                className={`cursor-pointer rounded-lg border px-3 py-2 ${form.kind === k.value ? "border-teal-600 bg-teal-50" : "border-slate-200"}`}
              >
                <input
                  type="radio"
                  name="kind"
                  className="sr-only"
                  checked={form.kind === k.value}
                  onChange={() => setForm({ ...form, kind: k.value })}
                />
                <span className="font-medium">{k.label}</span>
                <span className="block text-xs text-slate-500">{k.hint}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {form.kind === "number" && (
          <div className="grid grid-cols-3 gap-3 sm:col-span-2">
            <label className="text-sm">
              <span className="text-slate-600">Valor inicial</span>
              <input
                required
                inputMode="decimal"
                className={input}
                value={form.start_value ?? ""}
                onChange={(e) => setForm({ ...form, start_value: num(e.target.value) })}
              />
            </label>
            <label className="text-sm">
              <span className="text-slate-600">Valor alvo</span>
              <input
                required
                inputMode="decimal"
                className={input}
                value={form.target_value ?? ""}
                onChange={(e) => setForm({ ...form, target_value: num(e.target.value) })}
              />
            </label>
            <label className="text-sm">
              <span className="text-slate-600">Unidade</span>
              <input
                className={input}
                value={form.unit ?? ""}
                placeholder="km, kg…"
                onChange={(e) => setForm({ ...form, unit: e.target.value || null })}
              />
            </label>
          </div>
        )}
        {form.kind === "milestones" && !goal && (
          <label className="text-sm sm:col-span-2">
            <span className="text-slate-600">Etapas (uma por linha, dá para mudar depois)</span>
            <textarea
              rows={4}
              className={input}
              value={steps}
              onChange={(e) => setSteps(e.target.value)}
            />
          </label>
        )}
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={save.isPending}>
            Salvar
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
        </div>
        {save.isError && <p className="text-sm text-rose-700">{save.error.message}</p>}
      </form>
    </Card>
  );
}
