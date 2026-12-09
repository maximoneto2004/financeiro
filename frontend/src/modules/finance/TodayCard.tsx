import { useQuery } from "@tanstack/react-query";
import { ProgressBar } from "../../components/Progress";
import { Empty } from "../../components/ui";
import { formatBRL } from "../../lib/format";
import { api } from "./api";

export function FinanceToday() {
  const dashboard = useQuery({
    queryKey: ["dashboard", "all", "today"],
    queryFn: () => api.dashboard("all"),
  });
  const goals = useQuery({ queryKey: ["finance-goals", "all"], queryFn: () => api.goals("all") });
  const d = dashboard.data;
  if (!d) return <Empty>Carregando…</Empty>;
  const f = d.forecast;
  const monthly = goals.data?.monthly;
  const delivery = d.delivery;
  return (
    <div className="space-y-3 text-sm">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <p className="text-slate-500">Gasto no mês</p>
          <p className="text-xl font-semibold tabular-nums">{formatBRL(f.expense_so_far_cents)}</p>
        </div>
        <div>
          <p className="text-slate-500">Previsão até o fim</p>
          <p className="text-xl font-semibold tabular-nums">
            {formatBRL(f.projected_expense_cents)}
          </p>
        </div>
      </div>
      {monthly?.max_spend_cents ? (
        <div>
          <p className="flex justify-between text-xs text-slate-500">
            <span>Limite do mês</span>
            <span>
              {formatBRL(monthly.spent_cents)} de {formatBRL(monthly.max_spend_cents)}
            </span>
          </p>
          <ProgressBar
            share={monthly.spend_share ?? 0}
            tone={
              (monthly.spend_share ?? 0) >= 100
                ? "rose"
                : (monthly.spend_share ?? 0) >= 80
                  ? "amber"
                  : "teal"
            }
            className="mt-1"
          />
        </div>
      ) : null}
      <p className="text-slate-600">
        Saldo previsto no fim do mês:{" "}
        <strong className={f.projected_balance_cents < 0 ? "text-rose-700" : "text-emerald-700"}>
          {formatBRL(f.projected_balance_cents)}
        </strong>
      </p>
      {delivery.spent_cents > 0 && (
        <p className="text-xs text-slate-500">
          Delivery: {formatBRL(delivery.spent_cents)} em {delivery.orders} pedido
          {delivery.orders === 1 ? "" : "s"}
          {delivery.limit_cents ? ` (limite ${formatBRL(delivery.limit_cents)})` : ""}
        </p>
      )}
    </div>
  );
}

/** Money goals on "Hoje": net worth towards the next level, saving this month, reserves. */
export function FinanceGoalsToday() {
  const goals = useQuery({ queryKey: ["finance-goals", "all"], queryFn: () => api.goals("all") });
  const g = goals.data;
  if (!g) return <Empty>Carregando…</Empty>;
  const next = g.net_worth.next_goal;
  const save = g.monthly;
  const funds = g.funds.filter((f) => f.target_cents);
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="flex justify-between text-xs text-slate-500">
          <span>{next ? `Patrimônio · próxima: ${next.name}` : "Patrimônio"}</span>
          <span>
            {formatBRL(g.net_worth.value_cents)}
            {next ? ` de ${formatBRL(next.target_cents)}` : ""}
          </span>
        </p>
        {next ? (
          <ProgressBar share={next.share} className="mt-1" />
        ) : (
          <p className="text-emerald-700">Todas as metas de patrimônio batidas.</p>
        )}
      </div>
      {save.save_target_cents ? (
        <div>
          <p className="flex justify-between text-xs text-slate-500">
            <span>Guardar no mês</span>
            <span>
              {formatBRL(save.saved_cents)} de {formatBRL(save.save_target_cents)}
            </span>
          </p>
          <ProgressBar share={save.save_share ?? 0} className="mt-1" />
        </div>
      ) : null}
      {funds.slice(0, 3).map((f) => (
        <div key={f.id}>
          <p className="flex justify-between text-xs text-slate-500">
            <span>{f.name}</span>
            <span>
              {formatBRL(f.balance_cents)} de {formatBRL(f.target_cents ?? 0)}
            </span>
          </p>
          <ProgressBar share={f.share ?? 0} className="mt-1" />
        </div>
      ))}
      <a className="text-xs text-teal-700 hover:underline" href="#/financas/metas">
        Ver e ajustar metas
      </a>
    </div>
  );
}
