import type { FrontendModule } from "../types";
import { DocumentsPage } from "./DocumentsPage";
import { DocumentsToday } from "./TodayCard";

export const documentsModule: FrontendModule = {
  key: "documents",
  label: "Documentos",
  pages: [{ route: "documentos", label: "Vencimentos", render: () => <DocumentsPage /> }],
  today: [
    {
      key: "documents",
      title: "Vencimentos",
      route: "documentos",
      render: () => <DocumentsToday />,
    },
  ],
};
