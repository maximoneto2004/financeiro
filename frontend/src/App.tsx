import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Account, type Category, type Owner } from "./lib/api";
import { formatBRL, formatDate, formatMonth } from "./lib/format";

const ownerOptions: { value: Owner; label: string }[] = [
  { value: "all", label: "Tudo" },
  { value: "PF", label: "PF" },
  { value: "PJ", label: "PJ" },
];

const accountTypeLabel: Record<Account["type"], string> = {
  checking: "Conta corrente",
  credit_card: "Cartão de crédito",
  savings: "Poupança",
};

function OwnerToggle({ value, onChange }: { value: Owner; onChange: (o: Owner) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
      {ownerOptions.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          className={`rounded-md px-4 py-1.5 text-sm font-medium transition ${
            value === option.value ? "bg-teal-700 text-white" : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function StatCard({ label, value, tone }: { label: string; value: string; tone: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  );
}

function ApiStatus() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (health.isPending) return <span className="text-sm text-slate-500">Conectando…</span>;
  if (health.isError)
    return (
      <span className="rounded-full bg-red-100 px-3 py-1 text-sm text-red-700">API fora do ar</span>
    );
  return (
    <span className="rounded-full bg-emerald-100 px-3 py-1 text-sm text-emerald-800">
      API conectada · v{health.data.version}
    </span>
  );
}

export default function App() {
  const [owner, setOwner] = useState<Owner>("all");
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });
  const summary = useQuery({
    queryKey: ["summary", owner],
    queryFn: () => api.monthSummary(owner),
  });
  const accounts = useQuery({ queryKey: ["accounts", owner], queryFn: () => api.accounts(owner) });
  const transactions = useQuery({
    queryKey: ["transactions", owner],
    queryFn: () => api.transactions(owner),
  });
  const categories = useQuery({ queryKey: ["categories"], queryFn: api.categories });

  const categoryById = new Map<number, Category>(
    (categories.data ?? []).map((category) => [category.id, category]),
  );
  const accountById = new Map<number, Account>(
    (accounts.data ?? []).map((account) => [account.id, account]),
  );

  return (
    <div className="mx-auto max-w-6xl px-6 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Financeiro</h1>
          <p className="text-sm text-slate-500">Suas finanças, rodando só no seu computador.</p>
        </div>
        <div className="flex items-center gap-4">
          <ApiStatus />
          <OwnerToggle value={owner} onChange={setOwner} />
        </div>
      </header>

      {health.data?.demo_data && (
        <div className="mt-6 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Você está vendo <strong>dados fictícios de demonstração</strong>. Para apagá-los, pare o
          sistema e rode{" "}
          <code className="rounded bg-amber-100 px-1">python scripts/dev.py --clear-demo</code>.
        </div>
      )}

      <section className="mt-8">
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
              {transactions.data?.map((tx) => {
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
