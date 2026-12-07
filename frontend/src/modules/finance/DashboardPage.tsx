import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Button, Card, Empty, StatCard } from "../../components/ui";
import {
  formatBRL,
  formatCompactBRL,
  formatDate,
  formatMoney,
  formatMonth,
  formatShortMonth,
  percentChange,
} from "../../lib/format";
import { RecurringIncomeEditor } from "./RecurringIncomeEditor";
import { api, type Dashboard, type Owner } from "./api";

// Reference categorical palette (validated): slot 1 blue, slot 2 orange.
const SERIES_1 = "#257de0";
const SERIES_2 = "#f47230";
const GRID = "#e2e8f0";
const AXIS = "#64748b";

const legendText = (value: string) => <span style={{ color: "#334155" }}>{value}</span>;

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function addMonths(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function Change({
  current,
  previous,
  invert = false,
}: {
  current: number;
  previous: number;
  invert?: boolean;
}) {
  const change = percentChange(current, previous);
  if (change === null) return <span>sem base no mês anterior</span>;
  const worse = invert ? change < 0 : change > 0;
  return (
    <span className={worse ? "text-rose-700" : "text-emerald-700"}>
      {change > 0 ? "+" : ""}
      {change}% vs mês anterior ({formatBRL(previous)})
    </span>
  );
}

export function DashboardPage({ owner }: { owner: Owner }) {
  const [month, setMonth] = useState(currentMonth);
  const [editingIncome, setEditingIncome] = useState(false);
  const dashboard = useQuery({
    queryKey: ["dashboard", owner, month],
    queryFn: () => api.dashboard(owner, month),
  });
  const data = dashboard.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          onClick={() => setMonth(addMonths(month, -1))}
          aria-label="Mês anterior"
        >
          ‹
        </Button>
        <span className="min-w-40 text-center font-medium">{formatMonth(month)}</span>
        <Button
          variant="ghost"
          onClick={() => setMonth(addMonths(month, 1))}
          disabled={month >= currentMonth()}
          aria-label="Próximo mês"
        >
          ›
        </Button>
      </div>

      {!data ? (
        <Empty>{dashboard.isError ? "Não consegui carregar o painel." : "Carregando…"}</Empty>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Gastos do mês"
              value={formatBRL(data.current.expense_cents)}
              tone="text-rose-700"
              hint={
                <Change
                  current={data.current.expense_cents}
                  previous={data.previous.expense_cents}
                />
              }
            />
            <StatCard
              label="Entradas"
              value={formatBRL(data.current.income_cents)}
              tone="text-emerald-700"
              hint={
                <Change
                  current={data.current.income_cents}
                  previous={data.previous.income_cents}
                  invert
                />
              }
            />
            <StatCard
              label="Saldo do mês"
              value={formatBRL(data.current.income_cents - data.current.expense_cents)}
              hint="entradas menos gastos"
            />
            <StatCard
              label={data.forecast.is_current_month ? "Previsão de fechamento" : "Fechamento"}
              value={formatBRL(data.forecast.projected_balance_cents)}
              tone={data.forecast.projected_balance_cents < 0 ? "text-rose-700" : "text-slate-900"}
              hint={
                data.forecast.is_current_month
                  ? `gasto previsto ${formatBRL(data.forecast.projected_expense_cents)}`
                  : "mês encerrado"
              }
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <ForecastCard data={data} />
            <div className="space-y-6">
              <IncomeCard data={data} onEdit={() => setEditingIncome(!editingIncome)} />
              <DeliveryCard data={data} />
            </div>
          </div>
          {editingIncome && <RecurringIncomeEditor onClose={() => setEditingIncome(false)} />}

          <div className="grid gap-6 lg:grid-cols-2">
            <CategoryCard data={data} />
            <EvolutionCard data={data} />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <OwnerCard data={data} />
            <TopExpensesCard data={data} />
          </div>
        </>
      )}
    </div>
  );
}

function ForecastCard({ data }: { data: Dashboard }) {
  const f = data.forecast;
  const points = f.points.map((p) => ({
    day: Number(p.date.slice(8, 10)),
    realizado: p.actual_cents,
    previsto: p.projected_cents,
  }));
  return (
    <Card title="Como o mês vai fechar" className="lg:col-span-2">
      {f.is_current_month ? (
        <p className="mb-4 text-sm text-slate-600">
          Dia {f.days_elapsed} de {f.days_in_month}. Você gastou{" "}
          <strong>{formatBRL(f.expense_so_far_cents)}</strong> até agora. No ritmo atual (cerca de{" "}
          {formatBRL(f.daily_expense_rate_cents)} por dia, misturando este mês com a média dos 3
          anteriores), o mês fecha com <strong>{formatBRL(f.projected_expense_cents)}</strong> de
          gastos
          {f.pending_income_cents > 0 && (
            <>
              {" "}
              e ainda entram <strong>{formatBRL(f.pending_income_cents)}</strong> de renda prevista
            </>
          )}
          .
        </p>
      ) : (
        <p className="mb-4 text-sm text-slate-600">Saldo acumulado dia a dia no mês.</p>
      )}
      <div className="h-64" role="img" aria-label="Saldo acumulado do mês, realizado e previsto">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="day"
              tick={{ fill: AXIS, fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: GRID }}
            />
            <YAxis
              tickFormatter={formatCompactBRL}
              tick={{ fill: AXIS, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={56}
            />
            <ReferenceLine y={0} stroke={AXIS} strokeDasharray="2 2" />
            <Tooltip
              formatter={(value) => formatBRL(Number(value))}
              labelFormatter={(day) => `Dia ${day}`}
            />
            <Legend formatter={legendText} />
            <Line
              type="monotone"
              dataKey="realizado"
              name="Realizado"
              stroke={SERIES_1}
              strokeWidth={2}
              dot={false}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="previsto"
              name="Previsto"
              stroke={SERIES_1}
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function IncomeCard({ data, onEdit }: { data: Dashboard; onEdit: () => void }) {
  return (
    <Card
      title="Renda recorrente"
      action={
        <Button variant="ghost" onClick={onEdit}>
          Configurar
        </Button>
      }
    >
      {data.incomes.length === 0 ? (
        <p className="text-sm text-slate-500">
          Cadastre a renda que se repete todo mês (por exemplo, um valor fixo em dólar). Ela entra
          na previsão e é convertida pela cotação PTAX do Banco Central.
        </p>
      ) : (
        <ul className="space-y-3 text-sm">
          {data.incomes.map((inc) => (
            <li key={inc.id}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">
                  {inc.name} · {formatMoney(inc.amount_cents, inc.currency)}
                </span>
                {inc.received ? (
                  <Badge tone="green">recebida</Badge>
                ) : (
                  <Badge tone="amber">prevista</Badge>
                )}
              </div>
              <p className="text-xs text-slate-500">
                {inc.received
                  ? `Entrou ${formatBRL(inc.received.amount_cents)} em ${formatDate(inc.received.date)}`
                  : `Esperada em ${formatDate(inc.expected_date)}`}
                {inc.currency === "USD" &&
                  (inc.expected_brl_cents !== null
                    ? ` · pela PTAX de hoje: ${formatBRL(inc.expected_brl_cents)}`
                    : " · cotação do dólar indisponível agora (sem internet?)")}
              </p>
              {inc.received?.effective_rate && data.fx && (
                <p className="text-xs text-slate-500">
                  Câmbio efetivo R$ {Number(inc.received.effective_rate).toFixed(4)} vs PTAX R${" "}
                  {Number(data.fx.rate).toFixed(4)} (
                  {formatBRL(inc.received.amount_cents - (inc.expected_brl_cents ?? 0))} de
                  diferença)
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {data.fx && (
        <p className="mt-3 text-xs text-slate-400">
          PTAX venda R$ {Number(data.fx.rate).toFixed(4)} em {formatDate(data.fx.quoted_on)}
          {data.fx.stale && " (sem conexão, usando a última cotação salva)"}
        </p>
      )}
    </Card>
  );
}

function DeliveryCard({ data }: { data: Dashboard }) {
  const d = data.delivery;
  const share = d.limit_cents
    ? Math.min(100, Math.round((d.spent_cents / d.limit_cents) * 100))
    : null;
  const over = d.limit_cents !== null && d.spent_cents > d.limit_cents;
  const near = share !== null && share >= 80 && !over;
  return (
    <Card title="Delivery (iFood)">
      <p className={`text-2xl font-semibold tabular-nums ${over ? "text-rose-700" : ""}`}>
        {formatBRL(d.spent_cents)}
      </p>
      <p className="text-xs text-slate-500">
        {d.orders} pedidos
        {d.orders > 0 &&
          ` · ticket médio ${formatBRL(Math.round(d.spent_cents / d.orders))}`} ·{" "}
        <Change current={d.spent_cents} previous={d.previous_cents} />
      </p>
      {d.limit_cents !== null ? (
        <div className="mt-3">
          <div className="h-2 overflow-hidden rounded-full bg-slate-100">
            <div
              className={`h-full rounded-full ${over ? "bg-rose-600" : near ? "bg-amber-500" : "bg-teal-600"}`}
              style={{ width: `${share}%` }}
            />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {over ? "⚠️ Passou do limite de " : `${share}% do limite de `}
            {formatBRL(d.limit_cents)}
          </p>
        </div>
      ) : (
        <p className="mt-2 text-xs text-slate-500">Defina um limite mensal em Orçamentos.</p>
      )}
    </Card>
  );
}

function CategoryCard({ data }: { data: Dashboard }) {
  const max = Math.max(
    1,
    ...data.by_category.map((c) => Math.max(c.amount_cents, c.previous_cents)),
  );
  return (
    <Card title="Gastos por categoria">
      {data.by_category.length === 0 ? (
        <Empty>Sem gastos neste mês.</Empty>
      ) : (
        <ul className="space-y-3 text-sm">
          {data.by_category.slice(0, 10).map((c) => (
            <li key={c.category_id} title={`Mês anterior: ${formatBRL(c.previous_cents)}`}>
              <div className="flex justify-between">
                <span className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: c.color }} />
                  {c.name}
                </span>
                <span className="tabular-nums">{formatBRL(c.amount_cents)}</span>
              </div>
              <div className="mt-1 h-2 rounded bg-slate-100">
                <div
                  className="h-2 rounded"
                  style={{ width: `${(c.amount_cents / max) * 100}%`, backgroundColor: SERIES_1 }}
                />
              </div>
              <div className="mt-0.5 h-1 rounded bg-transparent">
                <div
                  className="h-1 rounded bg-slate-300"
                  style={{ width: `${(c.previous_cents / max) * 100}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 flex gap-4 text-xs text-slate-500">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-4 rounded" style={{ backgroundColor: SERIES_1 }} /> este mês
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-1 w-4 rounded bg-slate-300" /> mês anterior
        </span>
      </p>
    </Card>
  );
}

function EvolutionCard({ data }: { data: Dashboard }) {
  const rows = data.evolution.map((m) => ({
    month: formatShortMonth(m.month),
    Entradas: m.income_cents,
    Gastos: m.expense_cents,
  }));
  return (
    <Card title="Entradas × gastos nos últimos 12 meses">
      <div className="h-72" role="img" aria-label="Entradas e gastos por mês">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis
              dataKey="month"
              tick={{ fill: AXIS, fontSize: 11 }}
              tickLine={false}
              axisLine={{ stroke: GRID }}
            />
            <YAxis
              tickFormatter={formatCompactBRL}
              tick={{ fill: AXIS, fontSize: 12 }}
              tickLine={false}
              axisLine={false}
              width={56}
            />
            <Tooltip formatter={(value) => formatBRL(Number(value))} cursor={{ fill: "#f1f5f9" }} />
            <Legend formatter={legendText} />
            <Bar dataKey="Entradas" fill={SERIES_1} radius={[4, 4, 0, 0]} maxBarSize={18} />
            <Bar dataKey="Gastos" fill={SERIES_2} radius={[4, 4, 0, 0]} maxBarSize={18} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}

function OwnerCard({ data }: { data: Dashboard }) {
  return (
    <Card title="PF × PJ no mês">
      <div className="grid grid-cols-2 gap-4 text-sm">
        {data.by_owner.map((o) => (
          <div key={o.owner} className="rounded-lg bg-slate-50 p-3">
            <p className="text-xs font-semibold text-slate-500">{o.owner}</p>
            <p className="mt-1 text-emerald-700 tabular-nums">+ {formatBRL(o.income_cents)}</p>
            <p className="text-rose-700 tabular-nums">− {formatBRL(o.expense_cents)}</p>
            <p className="mt-1 border-t border-slate-200 pt-1 font-medium tabular-nums">
              {formatBRL(o.income_cents - o.expense_cents)}
            </p>
          </div>
        ))}
      </div>
    </Card>
  );
}

function TopExpensesCard({ data }: { data: Dashboard }) {
  return (
    <Card title="Maiores gastos do mês" className="lg:col-span-2">
      {data.top_expenses.length === 0 ? (
        <Empty>Sem gastos neste mês.</Empty>
      ) : (
        <ul className="divide-y divide-slate-100 text-sm">
          {data.top_expenses.map((tx) => (
            <li key={tx.id} className="flex justify-between gap-3 py-2">
              <span>
                <span className="mr-2 text-slate-400 tabular-nums">{formatDate(tx.date)}</span>
                {tx.description}
              </span>
              <span className="text-rose-700 tabular-nums">{formatBRL(tx.amount_cents)}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
