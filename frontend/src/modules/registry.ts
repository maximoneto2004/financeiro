import { agendaModule } from "./agenda";
import { documentsModule } from "./documents";
import { financeModule } from "./finance";
import { goalsModule } from "./goals";
import { habitsModule } from "./habits";
import { hubModule } from "./hub";
import { journalModule } from "./journal";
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
  goalsModule,
  documentsModule,
  journalModule,
  hubModule,
];
