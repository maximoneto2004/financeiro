import { useQuery } from "@tanstack/react-query";
import { StatCard } from "../../components/ui";
import { api, type Account, type Category, type Owner } from "./api";
import { formatBRL, formatDate, formatMonth } from "../../lib/format";

const accountTypeLabel: Record<Account["type"], string> = {
  checking: "Conta corrente",
  credit_card: "Cartão de crédito",
  savings: "Poupança",
};

export function HomePage({ owner }: { owner: Owner }) {
  const summary = useQuery({
    queryKey: ["summary", owner],
    queryFn: () => api.monthSummary(owner),
  });
  const accounts = useQuery({ queryKey: ["accounts", owner], queryFn: () => api.accounts(owner) });
  const transactions = useQuery({
    queryKey: ["transactions", owner],
    queryFn: () => api.transactions({ owner, limit: 15 }),
  });
  const categories = useQuery({ queryKey: ["categories"], queryFn: api.categories });

  const categoryById = new Map<number, Category>(
    (categories.data ?? []).map((category) => [category.id, category]),
  );
  const accountById = new Map<number, Account>(
    (accounts.data ?? []).map((account) => [account.id, account]),
  );

  return (
    <div>
      <section>
        <h2 className="text-sm font-medium tracking-wide text-slate-500 uppercase">
          {summary.data ? formatMonth(summary.data.month) : "Mês atual"}
        </h2>
        <div className="mt-3 grid gap-4 sm:grid-cols-3">
          <StatCard
            label="Entradas"
            value={summary.data ? formatBRL(summary.data.income_cents) : "—"}
            tone="text-emerald-700"
          />
          <StatCard
            label="Gastos"
            value={summary.data ? formatBRL(summary.data.expense_cents) : "—"}
            tone="text-rose-700"
          />
          <StatCard
            label="Saldo do mês"
            value={
              summary.data ? formatBRL(summary.data.income_cents - summary.data.expense_cents) : "—"
            }
            tone="text-slate-900"
          />
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Transferências entre suas contas e pagamentos de fatura não entram nos gastos.
        </p>
      </section>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="font-semibold">Contas</h2>
          <ul className="mt-3 divide-y divide-slate-100">
            {accounts.data?.map((account) => (
              <li key={account.id} className="flex items-center justify-between py-2.5">
                <div>
                  <p className="text-sm font-medium">{account.name}</p>
                  <p className="text-xs text-slate-500">
                    {account.institution} · {accountTypeLabel[account.type]}
                  </p>
                </div>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                  {account.owner_type}
                </span>
              </li>
            ))}
            {accounts.data?.length === 0 && (
              <li className="py-2.5 text-sm text-slate-500">Nenhuma conta ainda.</li>
            )}
          </ul>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <h2 className="font-semibold">Últimas transações</h2>
          <table className="mt-3 w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500">
                <th className="py-2 font-medium">Data</th>
                <th className="py-2 font-medium">Descrição</th>
                <th className="py-2 font-medium">Categoria</th>
                <th className="py-2 text-right font-medium">Valor</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transactions.data?.items.map((tx) => {
                const category = tx.category_id ? categoryById.get(tx.category_id) : undefined;
                return (
                  <tr key={tx.id}>
                    <td className="py-2 whitespace-nowrap text-slate-500 tabular-nums">
                      {formatDate(tx.date)}
                    </td>
                    <td className="py-2">
                      {tx.description}
                      <span className="block text-xs text-slate-400">
                        {accountById.get(tx.account_id)?.name}
                      </span>
                    </td>
                    <td className="py-2">
                      {tx.is_internal_transfer ? (
                        <span className="text-slate-400">Transferência interna</span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5">
                          <span
                            className="h-2 w-2 rounded-full"
                            style={{ backgroundColor: category?.color ?? "#a1a1aa" }}
                          />
                          {category?.name ?? "A categorizar"}
                        </span>
                      )}
                    </td>
                    <td
                      className={`py-2 text-right whitespace-nowrap tabular-nums ${
                        tx.amount_cents < 0 ? "text-rose-700" : "text-emerald-700"
                      }`}
                    >
                      {formatBRL(tx.amount_cents)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
