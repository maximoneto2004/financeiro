import type { FrontendModule } from "../types";
import { JournalPage } from "./JournalPage";
import { JournalToday } from "./TodayCard";

export const journalModule: FrontendModule = {
  key: "journal",
  label: "Diário",
  pages: [{ route: "diario", label: "Escrever", render: () => <JournalPage /> }],
  today: [{ key: "journal", title: "Diário", route: "diario", render: () => <JournalToday /> }],
};
