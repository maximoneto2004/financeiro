import type { FrontendModule } from "../types";
import { JournalPage } from "./JournalPage";

export const journalModule: FrontendModule = {
  key: "journal",
  label: "Diário",
  pages: [{ route: "diario", label: "Escrever", render: () => <JournalPage /> }],
};
