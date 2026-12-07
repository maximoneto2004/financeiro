import type { FrontendModule } from "../types";
import { TrainingToday } from "./TodayCard";
import { ExercisesPage } from "./ExercisesPage";
import { LogWorkoutPage } from "./LogWorkoutPage";
import { OverviewPage } from "./OverviewPage";

export const trainingModule: FrontendModule = {
  key: "training",
  label: "Treino",
  pages: [
    { route: "treino", label: "Painel", render: () => <OverviewPage /> },
    { route: "treino/registrar", label: "Registrar", render: () => <LogWorkoutPage /> },
    { route: "treino/exercicios", label: "Exercícios", render: () => <ExercisesPage /> },
  ],
  today: [{ key: "training", title: "Treino", route: "treino", render: () => <TrainingToday /> }],
};
