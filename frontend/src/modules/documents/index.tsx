import type { FrontendModule } from "../types";
import { DocumentsPage } from "./DocumentsPage";

export const documentsModule: FrontendModule = {
  key: "documents",
  label: "Documentos",
  pages: [{ route: "documentos", label: "Vencimentos", render: () => <DocumentsPage /> }],
};
