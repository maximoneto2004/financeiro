import type { FrontendModule } from "../types";
import { ReportsPage } from "./ReportsPage";

export const hubModule: FrontendModule = {
  key: "hub",
  label: "Hub",
  core: true,
  pages: [{ route: "relatorios", label: "Relatórios", render: () => <ReportsPage /> }],
};
