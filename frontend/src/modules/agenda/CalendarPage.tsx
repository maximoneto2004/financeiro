import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card } from "../../components/ui";
import { addMonths, currentMonth, toISODate } from "../../lib/dates";
import { formatDate, formatMonth } from "../../lib/format";
import { tasksApi } from "../tasks/api";
import { agendaApi, type AgendaEvent } from "./api";
import { daysBetween, monthGrid } from "./calendar";
import { DayPlan } from "./DayPlan";

const WEEK_HEADER = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];

/** Month calendar with events and tasks; clicking a day shows what there is to do. */
export function CalendarPage({ withTasks }: { withTasks: boolean }) {
  const today = toISODate(new Date());
  const [month, setMonth] = useState(currentMonth);
  const [selected, setSelected] = useState(today);
  const days = monthGrid(month);
  const first = days[0];
  const status = useQuery({ queryKey: ["agenda-status"], queryFn: agendaApi.status });
  const connected = Boolean(status.data?.connected);
  const events = useQuery({
    queryKey: ["agenda-events", first, days.length],
    queryFn: () => agendaApi.events(first, days.length),
    enabled: connected,
  });
  const tasks = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () => tasksApi.list("all"),
    enabled: withTasks,
  });
  const eventsOn = (day: string): AgendaEvent[] =>
    (events.data ?? []).filter((e) => e.start_date <= day && e.end_date >= day);
  const tasksOn = (day: string) => (tasks.data ?? []).filter((t) => t.due_date === day);

  const go = (delta: number) => {
    const next = addMonths(month, delta);
    setMonth(next);
    setSelected(next === currentMonth() ? today : `${next}-01`);
  };

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <Card
        title={<span className="inline-block first-letter:uppercase">{formatMonth(month)}</span>}
        action={
          <div className="flex items-center gap-1">
            <Button variant="ghost" onClick={() => go(-1)} aria-label="Mês anterior">
              ‹
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setMonth(currentMonth());
                setSelected(today);
              }}
            >
              Hoje
            </Button>
            <Button variant="ghost" onClick={() => go(1)} aria-label="Próximo mês">
              ›
            </Button>
          </div>
        }
      >
        <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg border border-slate-200 bg-slate-200 text-sm">
          {WEEK_HEADER.map((w) => (
            <div
              key={w}
              className="bg-slate-50 py-1.5 text-center text-xs font-medium text-slate-500"
            >
              {w}
            </div>
          ))}
          {days.map((day) => {
            const inMonth = day.startsWith(month);
            const dayEvents = eventsOn(day);
            const dayTasks = tasksOn(day);
            const items = [
              ...dayEvents.map((e) => ({
                key: `e${e.id}`,
                text: e.title,
                color: e.color ?? "#257de0",
                done: false,
              })),
              ...dayTasks.map((t) => ({ key: `t${t.id}`, text: t.title, color: "", done: t.done })),
            ];
            const isSelected = day === selected;
            return (
              <button
                key={day}
                type="button"
                onClick={() => setSelected(day)}
                aria-pressed={isSelected}
                aria-label={`${formatDate(day)}: ${items.length} item(ns)`}
                className={`flex min-h-24 flex-col gap-0.5 p-1.5 text-left align-top transition ${
                  isSelected
                    ? "bg-teal-50 ring-2 ring-teal-600 ring-inset"
                    : "bg-white hover:bg-slate-50"
                } ${inMonth ? "" : "text-slate-400"}`}
              >
                <span
                  className={`mb-0.5 inline-flex h-6 w-6 items-center justify-center rounded-full text-xs tabular-nums ${
                    day === today ? "bg-teal-700 font-semibold text-white" : ""
                  }`}
                >
                  {Number(day.slice(8))}
                </span>
                {items.slice(0, 3).map((item) => (
                  <span
                    key={item.key}
                    className={`flex items-center gap-1 truncate text-[11px] leading-4 ${item.done ? "text-slate-400 line-through" : ""}`}
                  >
                    {item.color ? (
                      <span
                        className="h-1.5 w-1.5 shrink-0 rounded-full"
                        style={{ background: item.color }}
                      />
                    ) : (
                      <span className="shrink-0 text-slate-400">☐</span>
                    )}
                    <span className="truncate">{item.text}</span>
                  </span>
                ))}
                {items.length > 3 && (
                  <span className="text-[11px] text-slate-500">+{items.length - 3}</span>
                )}
              </button>
            );
          })}
        </div>
        {connected && daysBetween(today, days.at(-1) ?? today) > 90 && (
          <p className="mt-2 text-xs text-slate-500">
            A agenda guarda compromissos de 14 dias atrás até 90 dias à frente.
          </p>
        )}
      </Card>
      <Card title={selected === today ? "Hoje" : formatDate(selected)}>
        <DayPlan
          day={selected}
          events={eventsOn(selected)}
          withTasks={withTasks}
          connected={connected}
        />
      </Card>
    </div>
  );
}
