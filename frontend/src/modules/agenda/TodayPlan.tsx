import { useQuery } from "@tanstack/react-query";
import { toISODate } from "../../lib/dates";
import { agendaApi } from "./api";
import { DayPlan } from "./DayPlan";

/** "Hoje": today's events and tasks (overdue ones included). */
export function TodayPlan({ withEvents, withTasks }: { withEvents: boolean; withTasks: boolean }) {
  const today = toISODate(new Date());
  const status = useQuery({
    queryKey: ["agenda-status"],
    queryFn: agendaApi.status,
    enabled: withEvents,
  });
  const connected = Boolean(status.data?.connected);
  const events = useQuery({
    queryKey: ["agenda-events", today, 1],
    queryFn: () => agendaApi.events(today, 1),
    enabled: connected,
  });
  return (
    <DayPlan
      day={today}
      events={(events.data ?? []).filter((e) => e.start_date <= today && e.end_date >= today)}
      withEvents={withEvents}
      withTasks={withTasks}
      connected={connected}
    />
  );
}
