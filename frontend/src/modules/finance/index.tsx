import type { FrontendModule } from "../types";
import { FinanceGoalsToday, FinanceToday } from "./TodayCard";
import { BudgetsPage } from "./BudgetsPage";
import { DashboardPage } from "./DashboardPage";
import { GoalsPage } from "./GoalsPage";
import { ImportPage } from "./ImportPage";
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
      render: ({ owner }) => <DashboardPage owner={owner} />,
    },
    {
      route: "financas/transacoes",
      label: "Transações",
      ownerFilter: true,
      render: ({ owner }) => <TransactionsPage owner={owner} />,
    },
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
    { route: "financas/regras", label: "Regras", render: () => <RulesPage /> },
    { route: "financas/importar", label: "Importar", render: () => <ImportPage /> },
    { route: "financas/sincronizacao", label: "Sincronização", render: () => <SyncPage /> },
  ],
  today: [
    { key: "finance", title: "Dinheiro do mês", route: "financas", render: () => <FinanceToday /> },
    {
      key: "finance-goals",
      title: "Metas de dinheiro",
      route: "financas/metas",
      render: () => <FinanceGoalsToday />,
    },
  ],
};
