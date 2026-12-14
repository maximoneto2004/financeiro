import type { FrontendModule } from "../types";
import { TasksPage } from "./TasksPage";

export const tasksModule: FrontendModule = {
  key: "tasks",
  label: "Tarefas",
  pages: [{ route: "tarefas", label: "Tarefas", section: "agenda", render: () => <TasksPage /> }],
};
