import type { FrontendModule } from "../types";
import { HabitsPage } from "./HabitsPage";
import { TasksPage } from "./TasksPage";
import { HabitsTodayCard, TasksTodayCard } from "./TodayCard";

export const habitsModule: FrontendModule = {
  key: "habits",
  label: "Hábitos e tarefas",
  pages: [
    { route: "habitos", label: "Hábitos", render: () => <HabitsPage /> },
    { route: "habitos/tarefas", label: "Tarefas", render: () => <TasksPage /> },
  ],
  today: [
    {
      key: "habits",
      title: "Hábitos de hoje",
      route: "habitos",
      render: () => <HabitsTodayCard />,
    },
    {
      key: "tasks",
      title: "Tarefas para hoje",
      route: "habitos/tarefas",
      render: () => <TasksTodayCard />,
    },
  ],
};
