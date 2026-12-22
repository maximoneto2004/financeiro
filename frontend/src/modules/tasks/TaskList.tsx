import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge } from "../../components/ui";
import { dueLabel, tasksApi, type Task } from "./api";

/** Tasks with a checkbox. Used on the tasks page and on "Hoje". */
export function TaskList({ tasks, onEdit }: { tasks: Task[]; onEdit?: (t: Task) => void }) {
  const qc = useQueryClient();
  const done = useMutation({
    mutationFn: ({ id, value }: { id: number; value: boolean }) => tasksApi.setDone(id, value),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["tasks"] });
      void qc.invalidateQueries({ queryKey: ["invoices"] });
    },
  });
  return (
    <ul className="divide-y divide-slate-100">
      {tasks.map((t) => {
        const due = dueLabel(t);
        return (
          <li key={t.id} className="flex items-start gap-3 py-2.5">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 accent-teal-700"
              checked={t.done}
              aria-label={t.done ? `Reabrir ${t.title}` : `Concluir ${t.title}`}
              onChange={(e) => done.mutate({ id: t.id, value: e.target.checked })}
            />
            <div className="min-w-0 flex-1">
              <p className={`text-sm ${t.done ? "text-slate-400 line-through" : ""}`}>
                {t.priority === 2 && !t.done && <span className="mr-1 text-rose-600">!</span>}
                {t.title}
              </p>
              {t.notes && <p className="truncate text-xs text-slate-500">{t.notes}</p>}
            </div>
            {due && !t.done && (
              <Badge tone={t.overdue ? "red" : due === "hoje" ? "amber" : "slate"}>
                {t.overdue ? `atrasada · ${due}` : due}
              </Badge>
            )}
            {t.link && (
              <a className="text-xs text-teal-700 hover:underline" href={`#/${t.link}`}>
                Abrir
              </a>
            )}
            {onEdit && !t.link && (
              <button
                type="button"
                className="text-xs text-teal-700 hover:underline"
                onClick={() => onEdit(t)}
              >
                Editar
              </button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
