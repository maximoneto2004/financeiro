import type { ReactNode } from "react";
import { TodayPlan } from "../agenda/TodayPlan";
import { DaySpending } from "../finance/TodayCard";
import { TrainingDay } from "../training/TodayCard";
import type { FrontendModule } from "../types";
import { greeting, longDate } from "./today";

function TodayCard({
  id,
  title,
  href,
  children,
  className = "",
}: {
  id: string;
  title: string;
  href: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}
      aria-labelledby={`today-${id}`}
    >
      <a
        id={`today-${id}`}
        href={`#/${href}`}
        className="mb-3 flex items-center justify-between font-semibold hover:text-teal-800"
      >
        {title}
        <span className="text-slate-300" aria-hidden>
          ›
        </span>
      </a>
      {children}
    </section>
  );
}

/** The hub's home: today's spending, what there is to do today and today's workout. */
export function TodayPage({ modules }: { modules: FrontendModule[] }) {
  const on = (key: string) => modules.some((m) => m.key === key);
  const withEvents = on("agenda");
  const withTasks = on("tasks");
  const any = on("finance") || withEvents || withTasks || on("training");
  return (
    <div className="space-y-6">
      <div>
        <p className="text-xl font-semibold">{greeting()}!</p>
        <p className="text-sm text-slate-500 first-letter:uppercase">{longDate()}</p>
      </div>
      {!any ? (
        <p className="text-sm text-slate-500">
          Ligue algum módulo no .env (MODULES) para ver o resumo do dia.
        </p>
      ) : (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          {on("finance") && (
            <TodayCard id="spending" title="Gastos de hoje" href="financas/transacoes">
              <DaySpending />
            </TodayCard>
          )}
          <div className="space-y-6">
            {(withEvents || withTasks) && (
              <TodayCard
                id="plan"
                title="Afazeres de hoje"
                href={withEvents ? "agenda/calendario" : "tarefas"}
              >
                <TodayPlan withEvents={withEvents} withTasks={withTasks} />
              </TodayCard>
            )}
            {on("training") && (
              <TodayCard id="training" title="Treino de hoje" href="treino">
                <TrainingDay />
              </TodayCard>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
