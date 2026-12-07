import type { FrontendModule } from "../types";
import { HabitsPage } from "./HabitsPage";
import { TasksPage } from "./TasksPage";

export const habitsModule: FrontendModule = {
  key: "habits",
  label: "Hábitos e tarefas",
  pages: [
    { route: "habitos", label: "Hábitos", render: () => <HabitsPage /> },
    { route: "habitos/tarefas", label: "Tarefas", render: () => <TasksPage /> },
  ],
};
