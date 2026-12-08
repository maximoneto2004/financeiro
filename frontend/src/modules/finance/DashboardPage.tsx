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
import {
  Donut,
  FlowChart,
  SpendingCalendar,
  type FlowLink,
  type FlowNode,
} from "../../components/charts";
import {
  Badge,
  Button,
  Collapsible,
  Empty,
  ExpandableRow,
  StatCard,
  Tabs,
  type TabItem,
} from "../../components/ui";
import {
  AXIS,
  GRID,
  OTHERS,
  PALETTE,
  SURFACE,
  foldSlices,
  type DonutSlice,
} from "../../lib/chartTheme";
import { toISODate } from "../../lib/dates";
import { usePersistentState } from "../../lib/storage";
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
import { api, type Analysis, type Dashboard, type Insight, type Owner, type Slice } from "./api";

const SERIES_1 = PALETTE[0];
const SERIES_2 = PALETTE[1];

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

type TabKey = "resumo" | "entradas" | "gastos" | "padroes" | "previsao";

const TABS: TabItem<TabKey>[] = [
  { key: "resumo", label: "Resumo" },
  { key: "entradas", label: "Entradas" },
  { key: "gastos", label: "Gastos" },
  { key: "padroes", label: "Padrões" },
  { key: "previsao", label: "Previsão" },
];

export function DashboardPage({ owner }: { owner: Owner }) {
  const [month, setMonth] = useState(currentMonth);
  const [tab, setTab] = usePersistentState<TabKey>("finance:dashboard-tab", "resumo");
  const [editingIncome, setEditingIncome] = useState(false);
  const dashboard = useQuery({
    queryKey: ["dashboard", owner, month],
    queryFn: () => api.dashboard(owner, month),
  });
  const analysis = useQuery({
    queryKey: ["analysis", owner, month],
    queryFn: () => api.analysis(owner, month),
  });
  const data = dashboard.data;
  const a = analysis.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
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
        <p className="text-xs text-slate-500">
          Todas as contas juntas, sem o dinheiro que você move entre contas suas nem pagamento de
          fatura.
        </p>
      </div>

      <Tabs tabs={TABS} value={tab} onChange={setTab} />

      {!data || !a ? (
        <Empty>
          {dashboard.isError || analysis.isError
            ? "Não consegui carregar o painel."
            : "Carregando…"}
        </Empty>
      ) : (
        <>
          {tab === "resumo" && <SummaryTab data={data} a={a} />}
          {tab === "entradas" && (
            <IncomeTab data={data} a={a} onEditIncome={() => setEditingIncome(!editingIncome)} />
          )}
          {tab === "gastos" && <ExpensesTab data={data} a={a} />}
          {tab === "padroes" && <PatternsTab a={a} />}
          {tab === "previsao" && (
            <div className="grid gap-5 lg:grid-cols-3">
              <ForecastCard data={data} />
              <IncomeCard data={data} onEdit={() => setEditingIncome(!editingIncome)} />
            </div>
          )}
          {editingIncome && <RecurringIncomeEditor onClose={() => setEditingIncome(false)} />}
        </>
      )}
    </div>
  );
}

// ---- Resumo --------------------------------------------------------------------------------

function StatRow({ data, a }: { data: Dashboard; a: Analysis }) {
  const balance = a.income_cents - a.expense_cents;
  return (
    <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <StatCard
        label={a.through ? "Entradas até hoje" : "Entradas"}
        value={formatBRL(a.income_cents)}
        tone="text-emerald-700"
        hint={
          a.through ? (
            `mês passado inteiro: ${formatBRL(a.previous_income_cents)}`
          ) : (
            <Change current={a.income_cents} previous={a.previous_income_cents} invert />
          )
        }
      />
      <StatCard
        label={a.through ? "Gastos até hoje" : "Gastos"}
        value={formatBRL(a.expense_cents)}
        tone="text-rose-700"
        hint={
          a.scheduled_expense_cents > 0 ? (
            `+ ${formatBRL(a.scheduled_expense_cents)} já lançados para depois de hoje`
          ) : a.through ? (
            `mês passado inteiro: ${formatBRL(a.previous_expense_cents)}`
          ) : (
            <Change current={a.expense_cents} previous={a.previous_expense_cents} />
          )
        }
      />
      <StatCard
        label={a.through ? "Sobrou até agora" : "Sobrou"}
        value={formatBRL(balance)}
        tone={balance < 0 ? "text-rose-700" : "text-slate-900"}
        hint={
          a.savings_rate !== null
            ? `${Math.round(a.savings_rate * 100)}% do que entrou`
            : "sem entradas no mês"
        }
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
  );
}

const TONE_ICON: Record<Insight["tone"], { icon: string; className: string }> = {
  good: { icon: "▲", className: "text-emerald-700" },
  bad: { icon: "▼", className: "text-rose-700" },
  neutral: { icon: "●", className: "text-slate-400" },
};

function SummaryTab({ data, a }: { data: Dashboard; a: Analysis }) {
  const flow = buildFlow(a);
  return (
    <div className="space-y-5">
      <StatRow data={data} a={a} />
      <Collapsible
        id="finance:insights"
        title="O que chama atenção"
        summary={`${a.insights.length} observações`}
      >
        {a.insights.length === 0 ? (
          <Empty>Sem observações para este mês ainda.</Empty>
        ) : (
          <ul className="space-y-2 text-sm">
            {a.insights.map((insight) => (
              <li key={insight.text} className="flex gap-2">
                <span className={`text-xs leading-5 ${TONE_ICON[insight.tone].className}`}>
                  {TONE_ICON[insight.tone].icon}
                </span>
                {insight.text}
              </li>
            ))}
          </ul>
        )}
      </Collapsible>
      <Collapsible
        id="finance:flow"
        title="De onde veio e para onde foi"
        summary={`${formatBRL(a.income_cents)} → ${formatBRL(a.expense_cents)}`}
      >
        {flow ? (
          <FlowChart
            nodes={flow.nodes}
            links={flow.links}
            ariaLabel="Fluxo das entradas para as categorias de gasto"
          />
        ) : (
          <Empty>Sem movimento neste mês.</Empty>
        )}
      </Collapsible>
      <div className="grid gap-5 lg:grid-cols-3">
        <EvolutionCard data={data} />
        <div className="space-y-5">
          <OwnerCard data={data} />
          <DeliveryCard data={data} />
        </div>
      </div>
    </div>
  );
}

/** income sources -> "Entradas" -> top categories (+ "Sobrou"). */
function buildFlow(a: Analysis): { nodes: FlowNode[]; links: FlowLink[] } | null {
  if (!a.income_cents && !a.expense_cents) return null;
  const nodes: FlowNode[] = [];
  const links: FlowLink[] = [];
  const sources = a.income_sources.filter((s) => s.cents > 0);
  sources.forEach((s) => nodes.push({ name: s.label, color: s.color }));
  if (a.expense_cents > a.income_cents) {
    nodes.push({ name: "Saldo de antes", color: "#94a3b8" });
  }
  const hub = nodes.length;
  nodes.push({ name: "Entradas", color: "#475569" });
  sources.forEach((s, i) => links.push({ source: i, target: hub, value: s.cents }));
  if (a.expense_cents > a.income_cents) {
    links.push({ source: hub - 1, target: hub, value: a.expense_cents - a.income_cents });
  }
  const shown = a.expenses.slice(0, 6);
  const rest = a.expenses.slice(6).reduce((sum, e) => sum + e.cents, 0);
  for (const e of shown) {
    nodes.push({ name: e.label, color: e.color });
    links.push({ source: hub, target: nodes.length - 1, value: e.cents });
  }
  if (rest > 0) {
    nodes.push({ name: "Outras", color: OTHERS });
    links.push({ source: hub, target: nodes.length - 1, value: rest });
  }
  if (a.income_cents > a.expense_cents) {
    nodes.push({ name: "Sobrou", color: "#008a17" });
    links.push({ source: hub, target: nodes.length - 1, value: a.income_cents - a.expense_cents });
  }
  return links.length ? { nodes, links } : null;
}

// ---- Entradas ------------------------------------------------------------------------------

const PIX = "Pix recebidos";
const OWN = "Do próprio titular";

function IncomeTab({
  data,
  a,
  onEditIncome,
}: {
  data: Dashboard;
  a: Analysis;
  onEditIncome: () => void;
}) {
  const [hidePix, setHidePix] = usePersistentState("finance:hide-pix", false);
  const [hideOwn, setHideOwn] = usePersistentState("finance:hide-own", false);
  const pix = a.income_sources.find((s) => s.label === PIX);
  const own = a.income_sources.find((s) => s.label === OWN);
  const sources = a.income_sources.filter(
    (s) => !(hidePix && s.label === PIX) && !(hideOwn && s.label === OWN),
  );
  const total = sources.reduce((sum, s) => sum + s.cents, 0);
  const maxPayer = Math.max(1, ...a.payers.map((p) => p.cents));
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-5">
        <Collapsible
          id="finance:income-sources"
          title="De onde veio o dinheiro"
          summary={formatBRL(total)}
          className="xl:col-span-3"
          action={
            (pix || own) && (
              <div className="flex flex-col items-end gap-1 text-xs text-slate-600">
                {pix && (
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={hidePix}
                      onChange={(e) => setHidePix(e.target.checked)}
                    />
                    Esconder Pix recebidos
                  </label>
                )}
                {own && (
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={hideOwn}
                      onChange={(e) => setHideOwn(e.target.checked)}
                    />
                    Esconder o que veio de você
                  </label>
                )}
              </div>
            )
          }
        >
          <Donut
            slices={sources.map((s) => ({
              key: s.key,
              label: s.label,
              color: s.color,
              cents: s.cents,
            }))}
            centerLabel={hidePix || hideOwn ? "Entradas (filtradas)" : "Entradas"}
            emptyText="Nenhuma entrada neste mês."
          />
          {hidePix && pix && (
            <p className="mt-3 text-xs text-slate-500">
              {formatBRL(pix.cents)} de Pix recebidos ficaram de fora ({pix.count} Pix).
            </p>
          )}
          {own && (
            <p className="mt-3 text-xs text-slate-500">
              “Do próprio titular” são Pix vindos de você mesmo (por exemplo, da conta PJ que ainda
              não está conectada): dinheiro que você moveu, não renda nova.
            </p>
          )}
        </Collapsible>
        <Collapsible
          id="finance:payers"
          title="Quem mandou"
          summary={`${a.payers.length} origens`}
          className="xl:col-span-2"
        >
          {a.payers.length === 0 ? (
            <Empty>Nenhuma entrada neste mês.</Empty>
          ) : (
            <ul className="space-y-2.5 text-sm">
              {a.payers.map((p) => (
                <li key={p.key}>
                  <div className="flex justify-between gap-2">
                    <span className="truncate">{p.label}</span>
                    <span className="tabular-nums">{formatBRL(p.cents)}</span>
                  </div>
                  <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                    <div
                      className="h-1.5 rounded-full"
                      style={{ width: `${(p.cents / maxPayer) * 100}%`, backgroundColor: p.color }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
          {!a.own_names_configured && pix && (
            <p className="mt-4 text-xs text-slate-500">
              Algum desses Pix é seu, vindo de outra conta? Ponha seu nome (e o da sua empresa) em{" "}
              <code>OWNER_NAMES</code> no <code>.env</code> e ele aparece separado como “Do próprio
              titular”.
            </p>
          )}
        </Collapsible>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <AccountsCard a={a} />
        <IncomeCard data={data} onEdit={onEditIncome} />
      </div>
    </div>
  );
}

function AccountsCard({ a }: { a: Analysis }) {
  const max = Math.max(1, ...a.accounts.flatMap((x) => [x.income_cents, x.expense_cents]));
  return (
    <Collapsible id="finance:accounts" title="Por conta" summary={`${a.accounts.length} contas`}>
      {a.accounts.length === 0 ? (
        <Empty>Sem movimento neste mês.</Empty>
      ) : (
        <ul className="space-y-3 text-sm">
          {a.accounts.map((acc) => (
            <li key={acc.label}>
              <p className="font-medium">{acc.label}</p>
              <div className="mt-1 grid grid-cols-[4.5rem_1fr_6rem] items-center gap-2 text-xs">
                <span className="text-slate-500">entrou</span>
                <div className="h-2 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full"
                    style={{
                      width: `${(acc.income_cents / max) * 100}%`,
                      backgroundColor: PALETTE[0],
                    }}
                  />
                </div>
                <span className="text-right tabular-nums">{formatBRL(acc.income_cents)}</span>
                <span className="text-slate-500">saiu</span>
                <div className="h-2 rounded-full bg-slate-100">
                  <div
                    className="h-2 rounded-full"
                    style={{
                      width: `${(acc.expense_cents / max) * 100}%`,
                      backgroundColor: PALETTE[1],
                    }}
                  />
                </div>
                <span className="text-right tabular-nums">{formatBRL(acc.expense_cents)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Collapsible>
  );
}

// ---- Gastos --------------------------------------------------------------------------------

function childSlices(parent: Slice): DonutSlice[] {
  const order = [...parent.children].map((c) => c.label).sort((x, y) => x.localeCompare(y));
  return parent.children.map((c) => ({
    key: c.key,
    label: c.label,
    color: PALETTE[order.indexOf(c.label) % PALETTE.length],
    cents: c.cents,
  }));
}

function ExpensesTab({ data, a }: { data: Dashboard; a: Analysis }) {
  const [drill, setDrill] = useState<string | null>(null);
  const parent = a.expenses.find((e) => e.key === drill) ?? null;
  const slices = parent
    ? childSlices(parent)
    : foldSlices(
        a.expenses.map((e) => ({ key: e.key, label: e.label, color: e.color, cents: e.cents })),
      );
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-5">
        <Collapsible
          id="finance:expense-donut"
          title={parent ? `Gastos › ${parent.label}` : "Para onde foi"}
          summary={formatBRL(parent ? parent.cents : a.expense_cents)}
          className="xl:col-span-3"
        >
          {parent && (
            <button
              type="button"
              className="mb-3 text-sm text-teal-700 hover:underline"
              onClick={() => setDrill(null)}
            >
              ‹ Voltar para todas as categorias
            </button>
          )}
          <Donut
            slices={slices}
            centerLabel={parent ? parent.label : "Gastos"}
            onSelect={parent ? undefined : (key) => setDrill(key)}
            selectable={(key) => key !== "__others"}
            emptyText="Sem gastos neste mês."
          />
          {!parent && a.expenses.length > 0 && (
            <p className="mt-3 text-xs text-slate-500">
              Clique numa categoria para ver as subcategorias.
            </p>
          )}
        </Collapsible>
        <Collapsible
          id="finance:merchants"
          title="Onde você mais gastou"
          summary={a.merchants[0]?.name}
          className="xl:col-span-2"
        >
          <MerchantList a={a} />
        </Collapsible>
      </div>
      <Collapsible
        id="finance:categories-vs"
        title="Categorias × mês anterior"
        summary={<Change current={a.expense_cents} previous={a.previous_expense_cents} />}
      >
        <CategoryRows a={a} />
      </Collapsible>
      <div className="grid gap-5 lg:grid-cols-3">
        <TopExpensesCard data={data} />
        <DeliveryCard data={data} />
      </div>
    </div>
  );
}

function Delta({ current, previous }: { current: number; previous: number }) {
  const diff = current - previous;
  if (!previous && !current) return null;
  if (!previous) return <span className="text-xs text-slate-500">novo</span>;
  if (Math.abs(diff) < 100) return <span className="text-xs text-slate-400">igual</span>;
  return (
    <span className={`text-xs tabular-nums ${diff > 0 ? "text-rose-700" : "text-emerald-700"}`}>
      {diff > 0 ? "▲" : "▼"} {formatBRL(Math.abs(diff))}
    </span>
  );
}

function CategoryRows({ a }: { a: Analysis }) {
  if (a.expenses.length === 0) return <Empty>Sem gastos neste mês.</Empty>;
  const max = Math.max(1, ...a.expenses.map((e) => Math.max(e.cents, e.previous_cents)));
  return (
    <div className="divide-y divide-slate-100 text-sm">
      {a.expenses.map((e) => (
        <ExpandableRow
          key={e.key}
          header={
            <div>
              <div className="flex items-center gap-2">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: e.color }}
                />
                <span className="min-w-0 flex-1 truncate">{e.label}</span>
                <Delta current={e.cents} previous={e.previous_cents} />
                <span className="w-24 text-right tabular-nums">{formatBRL(e.cents)}</span>
              </div>
              <div className="mt-1.5 ml-4.5 space-y-0.5">
                <div className="h-1.5 rounded-full bg-slate-100">
                  <div
                    className="h-1.5 rounded-full"
                    style={{ width: `${(e.cents / max) * 100}%`, backgroundColor: PALETTE[0] }}
                  />
                </div>
                <div className="h-1 rounded-full">
                  <div
                    className="h-1 rounded-full bg-slate-300"
                    style={{ width: `${(e.previous_cents / max) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          }
        >
          {e.children.length > 0 && (
            <ul className="space-y-1 text-slate-600">
              {e.children.map((c) => (
                <li key={c.key} className="flex justify-between gap-2">
                  <span>
                    {c.label} <span className="text-xs text-slate-400">· {c.count}x</span>
                  </span>
                  <span className="tabular-nums">{formatBRL(c.cents)}</span>
                </li>
              ))}
            </ul>
          )}
        </ExpandableRow>
      ))}
      <p className="flex gap-4 pt-3 text-xs text-slate-500">
        <span className="flex items-center gap-1.5">
          <span className="h-1.5 w-4 rounded" style={{ backgroundColor: PALETTE[0] }} /> este mês
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-1 w-4 rounded bg-slate-300" /> mês anterior
        </span>
      </p>
    </div>
  );
}

function MerchantList({ a }: { a: Analysis }) {
  if (a.merchants.length === 0) return <Empty>Sem gastos neste mês.</Empty>;
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {a.merchants.slice(0, 10).map((m) => (
        <li key={m.key} className="flex items-center gap-2 py-1.5">
          <span className="min-w-0 flex-1 truncate">
            {m.name}
            {m.person && (
              <span className="ml-2 align-middle">
                <Badge>Pix p/ pessoa</Badge>
              </span>
            )}
            {m.new && !m.person && (
              <span className="ml-2 align-middle">
                <Badge tone="blue">novo</Badge>
              </span>
            )}
          </span>
          <span className="text-xs text-slate-400">{m.count}x</span>
          <span className="w-24 text-right tabular-nums">{formatBRL(m.cents)}</span>
        </li>
      ))}
    </ul>
  );
}

// ---- Padrões -------------------------------------------------------------------------------

function PatternsTab({ a }: { a: Analysis }) {
  const today = toISODate(new Date());
  const heaviest = [...a.weekdays].sort((x, y) => y.average_cents - x.average_cents)[0];
  const weekdayRows = a.weekdays.map((w) => ({
    label: w.label.slice(0, 3),
    value: w.average_cents,
  }));
  const trendRows = a.trend_months.map((m, i) => {
    const row: Record<string, string | number> = { month: formatShortMonth(m) };
    for (const s of a.trend) row[s.name] = s.values[i];
    return row;
  });
  const spentDays = a.days.filter((d) => d.expense_cents > 0 && d.day <= today).length;
  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-2">
        <Collapsible
          id="finance:calendar"
          title="Calendário de gastos"
          summary={`${spentDays} dias com gasto`}
        >
          <SpendingCalendar days={a.days} today={today} />
        </Collapsible>
        <Collapsible
          id="finance:weekday"
          title="Quanto você gasta em cada dia da semana"
          summary={heaviest?.average_cents ? `mais: ${heaviest.label}` : undefined}
        >
          <p className="mb-3 text-xs text-slate-500">Média por dia nas últimas 12 semanas.</p>
          <div className="h-60" role="img" aria-label="Gasto médio por dia da semana">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={weekdayRows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis
                  dataKey="label"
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
                <Tooltip
                  formatter={(value) => [formatBRL(Number(value)), "média"]}
                  cursor={{ fill: "#f1f5f9" }}
                />
                <Bar
                  dataKey="value"
                  fill={PALETTE[0]}
                  radius={[4, 4, 0, 0]}
                  maxBarSize={36}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Collapsible>
      </div>
      <Collapsible
        id="finance:trend"
        title="Categorias nos últimos 6 meses"
        summary={`${a.trend.length} categorias`}
      >
        <div className="h-80" role="img" aria-label="Gastos por categoria nos últimos 6 meses">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={trendRows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis
                dataKey="month"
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
              <Tooltip
                formatter={(value) => formatBRL(Number(value))}
                cursor={{ fill: "#f1f5f9" }}
              />
              <Legend formatter={legendText} />
              {a.trend.map((s, i) => (
                <Bar
                  key={s.key}
                  dataKey={s.name}
                  stackId="month"
                  fill={s.color}
                  stroke={SURFACE}
                  strokeWidth={1}
                  maxBarSize={48}
                  isAnimationActive={false}
                  radius={i === a.trend.length - 1 ? [4, 4, 0, 0] : undefined}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Collapsible>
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
    <Collapsible
      id="finance:forecast"
      title="Como o mês vai fechar"
      summary={formatBRL(f.projected_balance_cents)}
      className="lg:col-span-2"
    >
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
    </Collapsible>
  );
}

function IncomeCard({ data, onEdit }: { data: Dashboard; onEdit: () => void }) {
  return (
    <Collapsible
      id="finance:recurring-income"
      title="Renda recorrente"
      summary={data.incomes.length ? `${data.incomes.length} cadastrada(s)` : "não configurada"}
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
    </Collapsible>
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
    <Collapsible id="finance:delivery" title="Delivery (iFood)" summary={formatBRL(d.spent_cents)}>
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
    </Collapsible>
  );
}

function EvolutionCard({ data }: { data: Dashboard }) {
  const rows = data.evolution.map((m) => ({
    month: formatShortMonth(m.month),
    Entradas: m.income_cents,
    Gastos: m.expense_cents,
  }));
  return (
    <Collapsible
      id="finance:evolution"
      title="Entradas × gastos nos últimos 12 meses"
      className="lg:col-span-2"
    >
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
    </Collapsible>
  );
}

function OwnerCard({ data }: { data: Dashboard }) {
  return (
    <Collapsible id="finance:owner" title="PF × PJ no mês">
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
    </Collapsible>
  );
}

function TopExpensesCard({ data }: { data: Dashboard }) {
  return (
    <Collapsible
      id="finance:top-expenses"
      title="Maiores gastos do mês"
      summary={data.top_expenses[0] ? formatBRL(data.top_expenses[0].amount_cents) : undefined}
      className="lg:col-span-2"
    >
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
    </Collapsible>
  );
}
