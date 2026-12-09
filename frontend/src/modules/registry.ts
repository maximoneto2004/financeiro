import { agendaModule } from "./agenda";
import { financeModule } from "./finance";
import { hubModule } from "./hub";
import { tasksModule } from "./tasks";
import { trainingModule } from "./training";
import type { FrontendModule } from "./types";

/** Every frontend module. The backend decides which are enabled (MODULES in .env). */
export const allModules: FrontendModule[] = [
  hubModule,
  financeModule,
  agendaModule,
  tasksModule,
  trainingModule,
];
