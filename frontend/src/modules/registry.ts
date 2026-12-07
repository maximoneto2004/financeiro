import { financeModule } from "./finance";
import { hubModule } from "./hub";
import { trainingModule } from "./training";
import type { FrontendModule } from "./types";

/** Every frontend module. The backend decides which are enabled (MODULES in .env). */
export const allModules: FrontendModule[] = [financeModule, trainingModule, hubModule];
