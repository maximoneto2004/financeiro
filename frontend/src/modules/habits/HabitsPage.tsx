import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Card, Empty } from "../../components/ui";
import { formatDate } from "../../lib/format";
import { HabitsToday } from "./HabitsToday";
import { WEEKDAY_SHORT, describeDays, habitsApi, type Habit, type HabitInput } from "./api";

const ICONS = ["✅", "💧", "📚", "🧘", "🏃", "😴", "🥗", "💊", "🦷", "✍️", "🎸", "🚭", "📵", "🙏"];
const EMPTY: HabitInput = {
  name: "",
  icon: "✅",
  target: 1,
  unit: null,
  days_mask: 0b1111111,
  active: true,
};

export function HabitsPage() {
  const habits = useQuery({ queryKey: ["habits", "all"], queryFn: () => habitsApi.list(true) });
  const [editing, setEditing] = useState<Habit | "new" | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const list = habits.data ?? [];
  const demo = list.some((h) => h.demo);
  const best = list.reduce((acc, h) => Math.max(acc, h.streak), 0);

  return (
    <div className="space-y-6">
      {demo && (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Estes hábitos são de demonstração. Crie o seu primeiro hábito e eles somem.
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card
          title="Hoje"
          action={best > 0 ? <Badge tone="amber">🔥 maior sequência: {best}</Badge> : undefined}
        >
          {habits.isLoading ? <Empty>Carregando…</Empty> : <HabitsToday habits={list} />}
        </Card>
        <Card
          title="Seus hábitos"
          action={
            <Button variant="ghost" onClick={() => setEditing("new")}>
              Novo hábito
            </Button>
          }
        >
          {list.length === 0 ? (
            <Empty>Crie um hábito para começar.</Empty>
          ) : (
            <ul className="divide-y divide-slate-100 text-sm">
              {list.map((h) => (
                <li key={h.id} className="flex items-center gap-3 py-2">
                  <button
                    type="button"
                    className="flex min-w-0 flex-1 items-center gap-2 text-left"
                    onClick={() => setSelected(selected === h.id ? null : h.id)}
                  >
                    <span aria-hidden>{h.icon}</span>
                    <span className={`truncate ${h.active ? "" : "text-slate-400 line-through"}`}>
                      {h.name}
                    </span>
                  </button>
                  <span className="text-xs text-slate-500">{describeDays(h.days_mask)}</span>
                  <span className="w-12 text-right text-xs tabular-nums text-slate-500">
                    {h.rate_30d === null ? "—" : `${h.rate_30d}%`}
                  </span>
                  <button
                    type="button"
                    className="text-xs text-teal-700 hover:underline"
                    onClick={() => setEditing(h)}
                  >
                    Editar
                  </button>
                </li>
              ))}
            </ul>
          )}
          {list.length > 0 && (
            <p className="mt-2 text-xs text-slate-400">% = dias cumpridos nos últimos 30.</p>
          )}
        </Card>
      </div>
      {editing && (
        <HabitForm
          key={editing === "new" ? "new" : editing.id}
          habit={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
        />
      )}
      {selected !== null && list.find((h) => h.id === selected) && (
        <HabitHistory habit={list.find((h) => h.id === selected)!} />
      )}
    </div>
  );
}

function HabitForm({ habit, onClose }: { habit: Habit | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<HabitInput>(
    habit
      ? {
          name: habit.name,
          icon: habit.icon,
          target: habit.target,
          unit: habit.unit,
          days_mask: habit.days_mask,
          active: habit.active,
        }
      : EMPTY,
  );
  const done = () => {
    void qc.invalidateQueries({ queryKey: ["habits"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: () => (habit ? habitsApi.update(habit.id, form) : habitsApi.create(form)),
    onSuccess: done,
  });
  const remove = useMutation({ mutationFn: () => habitsApi.remove(habit!.id), onSuccess: done });
  const toggleDay = (i: number) => {
    const mask = form.days_mask ^ (1 << i);
    if (mask) setForm({ ...form, days_mask: mask });
  };
  return (
    <Card title={habit ? `Editar: ${habit.name}` : "Novo hábito"}>
      <form
        className="grid gap-4 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label className="text-sm">
          <span className="text-slate-600">Nome</span>
          <input
            required
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="Ex.: Beber água"
          />
        </label>
        <div className="text-sm">
          <span className="text-slate-600">Ícone</span>
          <div className="mt-1 flex flex-wrap gap-1">
            {ICONS.map((icon) => (
              <button
                key={icon}
                type="button"
                className={`h-9 w-9 rounded-lg text-lg ${form.icon === icon ? "bg-teal-100 ring-2 ring-teal-600" : "hover:bg-slate-100"}`}
                onClick={() => setForm({ ...form, icon })}
              >
                {icon}
              </button>
            ))}
          </div>
        </div>
        <label className="text-sm">
          <span className="text-slate-600">Vezes por dia</span>
          <input
            type="number"
            min={1}
            max={100}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            value={form.target}
            onChange={(e) => setForm({ ...form, target: Number(e.target.value) || 1 })}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Unidade (opcional)</span>
          <input
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            value={form.unit ?? ""}
            onChange={(e) => setForm({ ...form, unit: e.target.value || null })}
            placeholder="copos, páginas…"
          />
        </label>
        <div className="text-sm">
          <span className="text-slate-600">Dias</span>
          <div className="mt-1 flex gap-1">
            {WEEKDAY_SHORT.map((d, i) => (
              <button
                key={i}
                type="button"
                aria-pressed={Boolean(form.days_mask & (1 << i))}
                className={`h-9 w-9 rounded-full text-sm font-medium ${
                  form.days_mask & (1 << i)
                    ? "bg-teal-700 text-white"
                    : "bg-slate-100 text-slate-500"
                }`}
                onClick={() => toggleDay(i)}
              >
                {d}
              </button>
            ))}
          </div>
        </div>
        <label className="flex items-center gap-2 self-end text-sm">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          Ativo
        </label>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" disabled={save.isPending}>
            Salvar
          </Button>
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          {habit && (
            <Button
              variant="danger"
              className="ml-auto"
              onClick={() => {
                if (window.confirm(`Apagar "${habit.name}" e todo o histórico?`)) remove.mutate();
              }}
            >
              Apagar
            </Button>
          )}
        </div>
        {save.isError && <p className="text-sm text-rose-700">{save.error.message}</p>}
      </form>
    </Card>
  );
}

function HabitHistory({ habit }: { habit: Habit }) {
  const qc = useQueryClient();
  const history = useQuery({
    queryKey: ["habits", "history", habit.id],
    queryFn: () => habitsApi.history(habit.id, 91),
  });
  const toggle = useMutation({
    mutationFn: ({ day, count }: { day: string; count: number }) =>
      habitsApi.checkin(habit.id, count, day),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["habits"] }),
  });
  const days = history.data?.days ?? [];
  // pad so the first column starts on Monday
  const first = days[0] ? (new Date(`${days[0][0]}T12:00:00`).getDay() + 6) % 7 : 0;
  const cells: ([string, number, boolean] | null)[] = [...Array(first).fill(null), ...days];
  return (
    <Card
      title={`${habit.icon} ${habit.name}: últimos 3 meses`}
      action={
        <span className="text-sm text-slate-500">
          sequência {habit.streak} · melhor {habit.best_streak}
        </span>
      }
    >
      <div className="flex gap-3">
        <div className="grid grid-rows-7 gap-1 text-[10px] leading-3 text-slate-400">
          {WEEKDAY_SHORT.map((d, i) => (
            <span key={i} className="h-3.5">
              {d}
            </span>
          ))}
        </div>
        <div className="grid grid-flow-col grid-rows-7 gap-1">
          {cells.map((cell, i) =>
            cell === null ? (
              <span key={i} className="h-3.5 w-3.5" />
            ) : (
              <button
                key={cell[0]}
                type="button"
                title={`${formatDate(cell[0])}: ${cell[1]}/${habit.target}`}
                aria-label={`${formatDate(cell[0])}, ${cell[1] >= habit.target ? "feito" : "não feito"}`}
                disabled={!cell[2]}
                onClick={() =>
                  toggle.mutate({ day: cell[0], count: cell[1] >= habit.target ? 0 : habit.target })
                }
                className={`h-3.5 w-3.5 rounded-sm ${
                  !cell[2]
                    ? "bg-slate-50"
                    : cell[1] >= habit.target
                      ? "bg-emerald-500"
                      : cell[1] > 0
                        ? "bg-emerald-200"
                        : "bg-slate-200 hover:bg-slate-300"
                }`}
              />
            ),
          )}
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        Clique num dia para marcar ou desmarcar (vale para dias que passaram). Criado em{" "}
        {formatDate(habit.created_on)}.
      </p>
    </Card>
  );
}
