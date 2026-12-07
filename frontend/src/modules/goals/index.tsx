import type { FrontendModule } from "../types";
import { GoalsPage } from "./GoalsPage";
import { GoalsToday } from "./TodayCard";

export const goalsModule: FrontendModule = {
  key: "goals",
  label: "Metas de vida",
  pages: [{ route: "metas-de-vida", label: "Metas", render: () => <GoalsPage /> }],
  today: [
    { key: "goals", title: "Metas de vida", route: "metas-de-vida", render: () => <GoalsToday /> },
  ],
};
