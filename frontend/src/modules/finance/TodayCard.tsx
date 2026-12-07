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
