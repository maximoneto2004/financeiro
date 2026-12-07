import type { FrontendModule } from "../types";
import { AgendaPage } from "./AgendaPage";

export const agendaModule: FrontendModule = {
  key: "agenda",
  label: "Agenda",
  pages: [{ route: "agenda", label: "Próximos dias", render: () => <AgendaPage /> }],
};
