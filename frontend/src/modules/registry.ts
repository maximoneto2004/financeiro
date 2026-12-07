import { agendaModule } from "./agenda";
import { financeModule } from "./finance";
import { habitsModule } from "./habits";
import { hubModule } from "./hub";
import { nutritionModule } from "./nutrition";
import { trainingModule } from "./training";
import type { FrontendModule } from "./types";

/** Every frontend module. The backend decides which are enabled (MODULES in .env). */
export const allModules: FrontendModule[] = [
  financeModule,
  agendaModule,
  trainingModule,
  nutritionModule,
  habitsModule,
  hubModule,
];
