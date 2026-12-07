import { useQuery } from "@tanstack/react-query";
import { DemoNote } from "../../components/DemoNote";
import { Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { HabitsToday } from "./HabitsToday";
import { TaskList } from "./TaskList";
import { habitsApi } from "./api";

export function HabitsTodayCard() {
  const habits = useQuery({ queryKey: ["habits", "active"], queryFn: () => habitsApi.list() });
  if (!habits.data) return <Empty>Carregando…</Empty>;
  if (!habits.data.length)
    return (
      <Empty>
        <a className="text-teal-700 hover:underline" href="#/habitos">
          Crie um hábito
        </a>{" "}
        para acompanhar aqui.
      </Empty>
    );
  return (
    <>
      {habits.data.some((h) => h.demo) && <DemoNote />}
      <HabitsToday habits={habits.data} compact />
    </>
  );
}

export function TasksTodayCard() {
  const today = toISODate(new Date());
  const tasks = useQuery({ queryKey: ["tasks", "open"], queryFn: () => habitsApi.tasks("open") });
  const list = (tasks.data ?? []).filter((t) => t.due_date && t.due_date <= today);
  const later = (tasks.data ?? []).length - list.length;
  return (
    <div>
      {list.length ? <TaskList tasks={list} /> : <Empty>Nenhuma tarefa para hoje.</Empty>}
      {later > 0 && (
        <p className="mt-2 text-xs text-slate-500">
          Mais {later} na{" "}
          <a className="text-teal-700 hover:underline" href="#/habitos/tarefas">
            lista de tarefas
          </a>
          .
        </p>
      )}
    </div>
  );
}
