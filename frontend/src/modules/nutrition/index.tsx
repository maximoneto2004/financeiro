import type { FrontendModule } from "../types";
import { NutritionToday } from "./TodayCard";
import { DayPage } from "./DayPage";
import { HistoryPage } from "./HistoryPage";

export const nutritionModule: FrontendModule = {
  key: "nutrition",
  label: "Alimentação",
  pages: [
    { route: "alimentacao", label: "Meu dia", render: () => <DayPage /> },
    { route: "alimentacao/historico", label: "Histórico e metas", render: () => <HistoryPage /> },
  ],
  today: [
    {
      key: "nutrition",
      title: "Alimentação",
      route: "alimentacao",
      render: () => <NutritionToday />,
    },
  ],
};
