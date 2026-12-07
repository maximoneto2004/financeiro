import type { FrontendModule } from "../types";
import { AgendaPage } from "./AgendaPage";
import { AgendaToday } from "./TodayCard";

export const agendaModule: FrontendModule = {
  key: "agenda",
  label: "Agenda",
  pages: [{ route: "agenda", label: "Próximos dias", render: () => <AgendaPage /> }],
  today: [
    { key: "agenda", title: "Agenda de hoje", route: "agenda", render: () => <AgendaToday /> },
  ],
};
