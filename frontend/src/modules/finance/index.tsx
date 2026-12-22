import type { FrontendModule } from "../types";
import { BudgetsPage } from "./BudgetsPage";
import { DashboardPage } from "./DashboardPage";
import { GoalsPage } from "./GoalsPage";
import { ImportPage } from "./ImportPage";
import { InvoicesPage } from "./InvoicesPage";
import { RulesPage } from "./RulesPage";
import { SubscriptionsPage } from "./SubscriptionsPage";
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
      monthFilter: true,
      render: ({ owner, month }) => <DashboardPage owner={owner} month={month} />,
    },
    {
      route: "financas/transacoes",
      label: "Transações",
      ownerFilter: true,
      render: ({ owner }) => <TransactionsPage owner={owner} />,
    },
    { route: "financas/notas", label: "Notas fiscais", render: () => <InvoicesPage /> },
    {
      route: "financas/orcamentos",
      label: "Orçamentos",
      ownerFilter: true,
      render: ({ owner }) => <BudgetsPage owner={owner} />,
    },
    {
      route: "financas/metas",
      label: "Metas",
      ownerFilter: true,
      render: ({ owner }) => <GoalsPage owner={owner} />,
    },
    {
      route: "financas/assinaturas",
      label: "Assinaturas",
      ownerFilter: true,
      render: ({ owner }) => <SubscriptionsPage owner={owner} />,
    },
    {
      route: "financas/sincronizacao",
      label: "Sincronização",
      section: "settings",
      render: () => <SyncPage />,
    },
    {
      route: "financas/importar",
      label: "Importar",
      section: "settings",
      render: () => <ImportPage />,
    },
    { route: "financas/regras", label: "Regras", section: "settings", render: () => <RulesPage /> },
  ],
};
