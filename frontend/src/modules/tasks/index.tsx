import type { FrontendModule } from "../types";
import { TasksPage } from "./TasksPage";
import { TasksTodayCard } from "./TodayCard";

export const tasksModule: FrontendModule = {
  key: "tasks",
  label: "Tarefas",
  pages: [{ route: "tarefas", label: "Tarefas", render: () => <TasksPage /> }],
  today: [
    {
      key: "tasks",
      title: "Tarefas para hoje",
      route: "tarefas",
      render: () => <TasksTodayCard />,
    },
  ],
};
