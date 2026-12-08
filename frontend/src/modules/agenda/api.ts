import { get, request } from "../../lib/http";

export interface AgendaCalendar {
  id: number;
  name: string;
  color: string | null;
  primary: boolean;
  selected: boolean;
}

export interface AgendaStatus {
  configured: boolean;
  connected: boolean;
  source: "ics" | "google" | null;
  ics_count: number;
  last_sync: string | null;
  redirect_uri: string;
  calendars: AgendaCalendar[];
}

export interface AgendaEvent {
  id: number;
  calendar: string;
  color: string | null;
  title: string;
  location: string | null;
  all_day: boolean;
  start: string;
  end: string;
  start_date: string;
  end_date: string;
  html_link: string | null;
}

export const agendaApi = {
  status: () => get<AgendaStatus>("/api/agenda/status"),
  events: (start: string, days: number) =>
    get<AgendaEvent[]>("/api/agenda/events", { start, days }),
  sync: () => request<{ calendars: number; events: number }>("POST", "/api/agenda/sync"),
  disconnect: () => request<void>("POST", "/api/agenda/disconnect"),
  setSelected: (id: number, selected: boolean) =>
    request<AgendaCalendar>("PATCH", `/api/agenda/calendars/${id}`, { body: { selected } }),
  connectUrl: "/api/agenda/connect",
};

/** "09:00" from a local ISO datetime. */
export function hhmm(iso: string): string {
  return iso.slice(11, 16);
}
