import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Empty } from "../../components/ui";
import { TaskList } from "../tasks/TaskList";
import { tasksApi } from "../tasks/api";
import { hhmm, type AgendaEvent } from "./api";
import { tasksForDay } from "./calendar";

export function EventList({ events }: { events: AgendaEvent[] }) {
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {events.map((e) => (
        <li key={e.id} className="flex gap-3 py-2">
          <span
            className="mt-1.5 h-2 w-2 shrink-0 rounded-full"
            style={{ background: e.color ?? "#257de0" }}
            aria-hidden
          />
          <span className="w-14 shrink-0 tabular-nums text-slate-500">
            {e.all_day ? "dia todo" : hhmm(e.start)}
          </span>
          <span className="min-w-0 flex-1">
            {e.title}
            {e.location && (
              <span className="block truncate text-xs text-slate-500">{e.location}</span>
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}

function QuickAdd({ day }: { day: string }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const add = useMutation({
    mutationFn: () =>
      tasksApi.create({ title: title.trim(), notes: null, due_date: day, priority: 1 }),
    onSuccess: () => {
      setTitle("");
      void qc.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
  return (
    <form
      className="mt-3 flex gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (title.trim()) add.mutate();
      }}
    >
      <input
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder="Nova tarefa para este dia"
        className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
      />
      <Button type="submit" disabled={!title.trim() || add.isPending}>
        Adicionar
      </Button>
    </form>
  );
}

/** What there is to do on a day: calendar events, then tasks (with a quick add). */
export function DayPlan({
  day,
  events,
  withTasks,
  withEvents = true,
  connected,
}: {
  day: string;
  events: AgendaEvent[];
  withTasks: boolean;
  withEvents?: boolean;
  connected: boolean;
}) {
  const tasks = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () => tasksApi.list("all"),
    enabled: withTasks,
  });
  const dayTasks = tasksForDay(tasks.data ?? [], day);
  return (
    <div className="space-y-4">
      {withEvents && (
        <div>
          <h3 className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">
            Compromissos
          </h3>
          {!connected ? (
            <Empty>
              <a className="text-teal-700 hover:underline" href="#/agenda">
                Conecte sua agenda
              </a>{" "}
              para ver os compromissos.
            </Empty>
          ) : events.length ? (
            <EventList events={events} />
          ) : (
            <p className="py-2 text-sm text-slate-500">Nada marcado.</p>
          )}
        </div>
      )}
      {withTasks && (
        <div>
          <h3 className="mb-1 text-xs font-semibold tracking-wide text-slate-500 uppercase">
            Tarefas
          </h3>
          {dayTasks.length ? (
            <TaskList tasks={dayTasks} />
          ) : (
            <p className="py-2 text-sm text-slate-500">Nenhuma tarefa.</p>
          )}
          <QuickAdd day={day} />
        </div>
      )}
    </div>
  );
}
