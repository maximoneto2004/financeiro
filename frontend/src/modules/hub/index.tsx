import type { FrontendModule } from "../types";
import { ReportsPage } from "./ReportsPage";
import { TodayPage } from "./TodayPage";

export const hubModule: FrontendModule = {
  key: "hub",
  label: "Hub",
  core: true,
  pages: [
    {
      route: "hoje",
      label: "Hoje",
      section: "hoje",
      render: ({ modules }) => <TodayPage modules={modules} />,
    },
    {
      route: "relatorios",
      label: "Relatórios",
      section: "settings",
      render: () => <ReportsPage />,
    },
  ],
};
