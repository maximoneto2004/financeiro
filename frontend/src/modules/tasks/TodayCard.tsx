import { useQuery } from "@tanstack/react-query";
import { Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { TaskList } from "./TaskList";
import { tasksApi } from "./api";

export function TasksTodayCard() {
  const today = toISODate(new Date());
  const tasks = useQuery({ queryKey: ["tasks", "open"], queryFn: () => tasksApi.list("open") });
  const list = (tasks.data ?? []).filter((t) => t.due_date && t.due_date <= today);
  const later = (tasks.data ?? []).length - list.length;
  return (
    <div>
      {list.length ? <TaskList tasks={list} /> : <Empty>Nenhuma tarefa para hoje.</Empty>}
      {later > 0 && (
        <p className="mt-2 text-xs text-slate-500">
          Mais {later} na{" "}
          <a className="text-teal-700 hover:underline" href="#/tarefas">
            lista de tarefas
          </a>
          .
        </p>
      )}
    </div>
  );
}
