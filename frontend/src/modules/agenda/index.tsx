import type { FrontendModule } from "../types";
import { AgendaPage } from "./AgendaPage";
import { CalendarPage } from "./CalendarPage";

export const agendaModule: FrontendModule = {
  key: "agenda",
  label: "Agenda",
  pages: [
    {
      route: "agenda/calendario",
      label: "Calendário",
      render: ({ modules }) => <CalendarPage withTasks={modules.some((m) => m.key === "tasks")} />,
    },
    { route: "agenda", label: "Próximos dias", render: () => <AgendaPage /> },
  ],
};
