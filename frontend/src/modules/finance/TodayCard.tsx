import { useQuery } from "@tanstack/react-query";
import { Donut } from "../../components/charts";
import { Empty } from "../../components/ui";
import { foldSlices } from "../../lib/chartTheme";
import { formatBRL } from "../../lib/format";
import { api } from "./api";

/** "Hoje": today's spending by category as a donut, plus the biggest entries. */
export function DaySpending() {
  const day = useQuery({ queryKey: ["finance-day", "all"], queryFn: () => api.day("all") });
  const d = day.data;
  if (!d) return <Empty>{day.isError ? "Não consegui carregar os gastos." : "Carregando…"}</Empty>;
  const slices = foldSlices(
    d.categories.map((c) => ({
      key: String(c.category_id),
      label: c.name,
      color: c.color,
      cents: c.amount_cents,
    })),
    6,
  );
  return (
    <div className="space-y-3">
      <Donut slices={slices} centerLabel="Gasto hoje" emptyText="Nenhum gasto hoje até agora." />
      {d.items.length > 0 && (
        <ul className="divide-y divide-slate-100 border-t border-slate-100 text-sm">
          {d.items.slice(0, 5).map((item, i) => (
            <li key={i} className="flex items-baseline justify-between gap-3 py-1.5">
              <span className="min-w-0 truncate">
                {item.description}
                <span className="ml-2 text-xs text-slate-500">{item.category}</span>
              </span>
              <span className="shrink-0 tabular-nums">{formatBRL(item.amount_cents)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
