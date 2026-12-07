import { useQuery } from "@tanstack/react-query";
import { Empty } from "../../components/ui";
import { toISODate } from "../../lib/dates";
import { agendaApi, hhmm } from "./api";

export function AgendaToday() {
  const today = toISODate(new Date());
  const status = useQuery({ queryKey: ["agenda-status"], queryFn: agendaApi.status });
  const events = useQuery({
    queryKey: ["agenda-events", today, 2],
    queryFn: () => agendaApi.events(today, 2),
    enabled: Boolean(status.data?.connected),
  });
  if (status.data && !status.data.connected)
    return (
      <Empty>
        <a className="text-teal-700 hover:underline" href="#/agenda">
          Conecte o Google Agenda
        </a>{" "}
        para ver seus compromissos aqui.
      </Empty>
    );
  const list = events.data ?? [];
  const todayEvents = list.filter((e) => e.start_date <= today && e.end_date >= today);
  const tomorrow = list.filter((e) => e.start_date > today);
  if (!todayEvents.length)
    return (
      <Empty>
        Nada marcado para hoje.
        {tomorrow.length > 0 && ` Amanhã: ${tomorrow[0].title}.`}
      </Empty>
    );
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {todayEvents.map((e) => (
        <li key={e.id} className="flex gap-3 py-2">
          <span className="w-16 shrink-0 tabular-nums text-slate-500">
            {e.all_day ? "dia todo" : hhmm(e.start)}
          </span>
          <span className="flex-1">
            {e.title}
            {e.location && <span className="block text-xs text-slate-500">{e.location}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}
