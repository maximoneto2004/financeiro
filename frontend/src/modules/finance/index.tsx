import type { FrontendModule } from "../types";
import { HomePage } from "./HomePage";
import { SyncPage } from "./SyncPage";

export const financeModule: FrontendModule = {
  key: "finance",
  label: "Finanças",
  pages: [
    {
      route: "financas",
      label: "Visão geral",
      ownerFilter: true,
      render: ({ owner }) => <HomePage owner={owner} />,
    },
    { route: "financas/sincronizacao", label: "Sincronização", render: () => <SyncPage /> },
  ],
};
