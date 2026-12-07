import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, Empty } from "../../components/ui";
import { habitsApi, type Task, type TaskInput } from "./api";
import { TaskList } from "./TaskList";

const PRIORITIES = [
  { value: 0, label: "Baixa" },
  { value: 1, label: "Normal" },
  { value: 2, label: "Alta" },
];

export function TasksPage() {
  const qc = useQueryClient();
  const open = useQuery({ queryKey: ["tasks", "open"], queryFn: () => habitsApi.tasks("open") });
  const [showDone, setShowDone] = useState(false);
  const done = useQuery({
    queryKey: ["tasks", "done"],
    queryFn: () => habitsApi.tasks("done"),
    enabled: showDone,
  });
  const [editing, setEditing] = useState<Task | null>(null);
  const clear = useMutation({
    mutationFn: habitsApi.clearDone,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
  const list = open.data ?? [];
  const groups: [string, Task[]][] = [
    ["Atrasadas", list.filter((t) => t.overdue)],
    ["Com prazo", list.filter((t) => t.due_date && !t.overdue)],
    ["Sem prazo", list.filter((t) => !t.due_date)],
  ];
  return (
    <div className="space-y-6">
      <TaskForm key={editing?.id ?? "new"} task={editing} onDone={() => setEditing(null)} />
      <Card title="A fazer">
        {open.isLoading ? (
          <Empty>Carregando…</Empty>
        ) : list.length === 0 ? (
          <Empty>Nada pendente. 🎉</Empty>
        ) : (
          <div className="space-y-4">
            {groups.map(([label, tasks]) =>
              tasks.length ? (
                <div key={label}>
                  <p
                    className={`text-xs font-semibold uppercase tracking-wide ${label === "Atrasadas" ? "text-rose-700" : "text-slate-500"}`}
                  >
                    {label}
                  </p>
                  <TaskList tasks={tasks} onEdit={setEditing} />
                </div>
              ) : null,
            )}
          </div>
        )}
      </Card>
      <Card
        title="Concluídas (30 dias)"
        action={
          <div className="flex gap-2">
            {showDone && (done.data?.length ?? 0) > 0 && (
              <Button variant="ghost" onClick={() => clear.mutate()}>
                Apagar concluídas
              </Button>
            )}
            <Button variant="ghost" onClick={() => setShowDone(!showDone)}>
              {showDone ? "Esconder" : "Mostrar"}
            </Button>
          </div>
        }
      >
        {showDone &&
          ((done.data ?? []).length ? (
            <TaskList tasks={done.data ?? []} />
          ) : (
            <Empty>Nenhuma tarefa concluída nos últimos 30 dias.</Empty>
          ))}
      </Card>
    </div>
  );
}

function TaskForm({ task, onDone }: { task: Task | null; onDone: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<TaskInput>(
    task
      ? { title: task.title, notes: task.notes, due_date: task.due_date, priority: task.priority }
      : { title: "", notes: null, due_date: null, priority: 1 },
  );
  const finish = () => {
    void qc.invalidateQueries({ queryKey: ["tasks"] });
    setForm({ title: "", notes: null, due_date: null, priority: 1 });
    onDone();
  };
  const save = useMutation({
    mutationFn: () => (task ? habitsApi.updateTask(task.id, form) : habitsApi.createTask(form)),
    onSuccess: finish,
  });
  const remove = useMutation({
    mutationFn: () => habitsApi.removeTask(task!.id),
    onSuccess: finish,
  });
  return (
    <Card title={task ? "Editar tarefa" : "Nova tarefa"}>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (form.title.trim()) save.mutate();
        }}
      >
        <label className="min-w-60 flex-1 text-sm">
          <span className="text-slate-600">O que fazer</span>
          <input
            required
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="Ex.: Agendar dentista"
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Prazo</span>
          <input
            type="date"
            className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
            value={form.due_date ?? ""}
            onChange={(e) => setForm({ ...form, due_date: e.target.value || null })}
          />
        </label>
        <label className="text-sm">
          <span className="text-slate-600">Prioridade</span>
          <select
            className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
            value={form.priority}
            onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
          >
            {PRIORITIES.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
        <label className="w-full text-sm">
          <span className="text-slate-600">Notas (opcional)</span>
          <input
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            value={form.notes ?? ""}
            onChange={(e) => setForm({ ...form, notes: e.target.value || null })}
          />
        </label>
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            {task ? "Salvar" : "Adicionar"}
          </Button>
          {task && (
            <>
              <Button variant="ghost" onClick={onDone}>
                Cancelar
              </Button>
              <Button variant="danger" onClick={() => remove.mutate()}>
                Apagar
              </Button>
            </>
          )}
        </div>
      </form>
    </Card>
  );
}
