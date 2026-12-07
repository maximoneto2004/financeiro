import type { FrontendModule } from "../types";
import { DashboardPage } from "./DashboardPage";
import { SyncPage } from "./SyncPage";
import { TransactionsPage } from "./TransactionsPage";

export const financeModule: FrontendModule = {
  key: "finance",
  label: "Finanças",
  pages: [
    {
      route: "financas",
      label: "Painel",
      ownerFilter: true,
      render: ({ owner }) => <DashboardPage owner={owner} />,
    },
    {
      route: "financas/transacoes",
      label: "Transações",
      ownerFilter: true,
      render: ({ owner }) => <TransactionsPage owner={owner} />,
    },
    { route: "financas/sincronizacao", label: "Sincronização", render: () => <SyncPage /> },
  ],
};
