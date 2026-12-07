import type { FrontendModule } from "../types";
import { GoalsPage } from "./GoalsPage";

export const goalsModule: FrontendModule = {
  key: "goals",
  label: "Metas de vida",
  pages: [{ route: "metas-de-vida", label: "Metas", render: () => <GoalsPage /> }],
};
